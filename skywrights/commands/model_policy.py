"""Map specializations to capabilities, then resolve each capability once per launcher."""

import argparse
from dataclasses import asdict, dataclass
import hashlib
import json
import os
from pathlib import Path
import re
import sys

from skywrights.infra import envvars, state
from skywrights.plan import commands

ROLES = {"ticket-builder": "builder", "ticket-reviewer": "reviewer", "flow-tester": "tester",
         "flow-scout": "scout", "flow-web": "web", "flow-architect": "architect", "flow-designer": "designer",
         "flow-po": "po", "flow-advisor": "advisor", "feature-planner": "planner", "plan-reviewer": "plan-reviewer",
         "flow-lens": "lens", "flow-skeptic": "skeptic", "flow-helper": "helper", "flow-review-helper": "review-helper"}
TIERS = {"lightweight": ("scout", "web"), "standard": ("builder", "reviewer", "tester", "helper", "review-helper"),
         "smart": ("architect", "designer", "po", "advisor", "planner", "plan-reviewer", "lens", "skeptic", "decider")}
TIER = {role: tier for tier, roles in TIERS.items() for role in roles}
# Entries follow TIERS order. An explicit operator mapping can add a provider without changing the role table.
PROVIDERS = {
    "claude": {"economy": ("haiku", "sonnet", "sonnet"), "balanced": ("haiku", "sonnet", "sonnet"),
               "quality": ("haiku", "sonnet", "opus")},
    "codex": {"economy": ("luna", "sol", "sol"), "balanced": ("luna", "sol", "sol"),
              "quality": ("luna", "sol", "astra")},
}
EFFORT = {"economy": ("low", "low", "medium"), "balanced": ("low", "medium", "high"),
          "quality": ("low", "medium", "high")}
DEFAULTS = {"luna": "gpt-6-luna", "sol": "gpt-6.2-sol", "astra": "gpt-6.3-astra"}
MODEL = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:/+-]{0,119}")
FAMILY = re.compile(r"gpt-(\d{1,4}(?:\.\d{1,4})*)-(luna|sol|astra)")


@dataclass(frozen=True)
class Choice:
    provider: str
    role: str
    tier: str
    model: str
    effort: str
    source: str


def _pairs(value, key, valid):
    pairs = {}
    for part in (value or "").split(","):
        if not part.strip():
            continue
        name, _, value = part.partition("=")
        name, value = name.strip(), value.strip()
        if name not in valid or not MODEL.fullmatch(value) or name in pairs:
            raise ValueError("%s: bad part %r, use a unique key from %s and a model ID" %
                             (key, part, ", ".join(sorted(valid))))
        pairs[name] = value
    return pairs


def _catalog(provider, env, discover):
    """An explicit inventory is authoritative. Local discovery never starts an agent or makes a network call."""
    value = envvars.get("available_models", "", environ=env).strip()
    if value:
        names = [item.strip() for item in value.split(",")]
        if not all(MODEL.fullmatch(name) for name in names):
            raise ValueError("the available_models setting needs comma-separated model IDs")
        return "operator", dict.fromkeys(names)
    if discover and provider == "codex":
        home = Path(env.get("CODEX_HOME") or Path.home() / ".codex")
        path = home / "models_cache.json"
        if path.is_file():
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                known = {}
                for item in data["models"]:
                    if item.get("visibility", "list") != "list" or item.get("supported_in_api") is False:
                        continue
                    slug = item["slug"]
                    if isinstance(slug, str) and MODEL.fullmatch(slug):
                        known[slug] = {level["effort"] for level in item.get("supported_reasoning_levels", [])}
                if not known:
                    raise ValueError
                return "local catalog", known
            except (OSError, ValueError, AttributeError, KeyError, TypeError) as err:
                raise ValueError("Cannot read Codex model catalog. Refresh it or set available_models in SKYWRIGHTS_INTERNAL") from err
    return "unverified", {}


def _family(name, available, effort):
    if not available:
        return DEFAULTS[name]
    candidates = []
    for slug, levels in available.items():
        match = FAMILY.fullmatch(slug)
        if match and match[2] == name and (not levels or effort in levels):
            candidates.append((tuple(map(int, match[1].split("."))), slug))
    if not candidates:
        raise ValueError("No available Codex %s model for %s effort. Set model_tiers in SKYWRIGHTS_INTERNAL explicitly" % (name, effort))
    return max(candidates)[1]


class Router:
    def __init__(self, launcher, env, document=None, *, discover=False):
        requested = document.value("Model policy").strip() if document else ""
        self.policy = (envvars.get("model_policy", environ=env) or requested or "balanced").strip().lower()
        if self.policy not in EFFORT:
            raise ValueError("Model policy must be economy, balanced or quality")
        self.escalation = envvars.get("model_escalation", environ=env) or "off"
        if self.escalation not in ("off", "advisor"):
            raise ValueError("the model_escalation setting must be off or advisor")
        self.launcher = launcher
        self.provider = (envvars.get("model_provider", environ=env) or "claude") if launcher == "subagent" else launcher
        if not re.fullmatch(r"[a-z][a-z0-9_-]{0,31}", self.provider):
            raise ValueError("Invalid model provider")
        self.inventory, available = _catalog(self.provider, env, discover)
        tiers = _pairs(envvars.get("model_tiers", environ=env), "model_tiers", TIERS)
        overrides = _pairs(env.get("SKYWRIGHTS_MODELS"), "SKYWRIGHTS_MODELS", TIER)
        adapter = "claude" if launcher == "fake" else self.provider
        if adapter not in PROVIDERS and set(tiers) != set(TIERS):
            raise ValueError("Set model_tiers in SKYWRIGHTS_INTERNAL for lightweight, standard and smart with a custom provider")
        self.choices = {}
        for role, tier in TIER.items():
            index = list(TIERS).index(tier)
            effort = EFFORT[self.policy][index]
            model = overrides.get(role)
            if role in ("planner", "plan-reviewer", "lens", "skeptic"):
                model = model or overrides.get("decider")
            if model or tier in tiers:
                source = "role" if model else "tier"
                model, effort = model or tiers[tier], ""
                if model == "default":
                    if self.inventory == "operator" or source == "tier":
                        raise ValueError("default cannot satisfy an inventory or tier mapping")
                    model = ""
            else:
                source = "policy"
                model = PROVIDERS[adapter][self.policy][index]
                if adapter == "codex":
                    model = _family(model, available, effort)
                elif model == "haiku":
                    effort = ""
            if available and model and model not in available:
                raise ValueError("Model %s for %s is unavailable in %s. Check model overrides" %
                                 (model, role, self.inventory))
            self.choices[role] = Choice(self.provider, role, tier, model, effort, source)

    def choice(self, agent):
        return self.choices[ROLES.get(agent, agent if agent in TIER else "decider")]

    def fingerprint(self):
        data = [self.policy, self.escalation, self.launcher, [asdict(choice) for choice in self.choices.values()]]
        return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()

    def describe(self, role=None):
        if role and role not in ROLES and role not in TIER:
            raise ValueError("Unknown role " + role)
        return dict(policy=self.policy, provider=self.provider, inventory=self.inventory, escalation=self.escalation,
                    agents={name: asdict(self.choice(name)) for name in ([role] if role else ROLES)})


def for_feature(launcher, top, feature, env, document=None):
    if document is None:
        config = commands.resolve(Path(top) / (envvars.get("dir", environ=env) or "plans") / feature, top) if feature else commands.project(top)
        if config.is_symlink():
            raise ValueError("Model settings require a regular commands.md")
        document = commands.optional(config)
    for issue in document.errors:
        if "Model policy" in issue:
            raise ValueError(issue)
    return Router(launcher, env, document, discover=True)


def check_binding(router, top, feature, resume=False):
    folder = Path(top) / state.STATE_DIR
    paths = [folder / ("layout-" + feature + ".json")]
    if resume:
        paths.append(folder / ("result-" + feature + ".json"))
    for binding in paths:
        if binding.is_symlink():
            raise ValueError("Refusing linked model assignment state")
        if not binding.is_file():
            continue
        saved = json.loads(binding.read_text(encoding="utf-8"))
        if not isinstance(saved, dict) or saved.get("model_binding", router.fingerprint()) != router.fingerprint():
            raise ValueError("Restore the approved model policy, launcher and model assignments to resume")


def main(argv):
    parser = argparse.ArgumentParser(prog="skywrights retro --models", description="Preview role assignments without launching agents")
    parser.add_argument("feature", nargs="?")
    parser.add_argument("--launcher", default=os.getenv("SKYWRIGHTS_LAUNCHER") or "claude", choices=("claude", "codex", "subagent"))
    parser.add_argument("--role")
    args = parser.parse_args(argv)
    if args.feature and not state.plain_feature(args.feature):
        parser.error("invalid feature name")
    try:
        print(json.dumps(for_feature(args.launcher, Path.cwd(), args.feature, os.environ).describe(args.role), indent=2))
        return 0
    except (OSError, ValueError) as err:
        print("skywrights retro --models: %s" % err, file=sys.stderr)
        return 2
