# Model routing

Skywrights selects the specialist and capability. The launcher translates that choice to a model and reasoning effort. The parent orchestrator keeps its own model. A repository can use the balanced default without any changes.

## Preview assignments

~~~sh
skywrights retro --models --launcher codex
skywrights retro --models --launcher claude --role feature-planner
~~~

The optional feature selects the same commands file used by the plan. Without it, the preview reads the shared project file. This command starts no agents. The launcher setting defaults to Claude. Select the actual provider in the command or environment.

| Tier | Roles | Claude balanced | Codex balanced |
|---|---|---|---|
| Lightweight | Code scout, web researcher | Haiku | Luna, low |
| Standard | Builder, implementation tester, ticket and story reviewers | Sonnet, medium | Sol, medium |
| Smart | Planner, plan reviewer, product owner, designer, architect, advisor, lens, skeptic and other decision roles | Sonnet, high | Sol, high |

The tester who writes tests has a different assignment from the read-only advisor who answers a testing question. The existing authorization and review rules apply at all tiers. An agent cannot approve new scope by asking a more capable model.

## Configure a run

Set one optional line in the effective commands.md file.

~~~text
Model policy: balanced
~~~

- **economy** uses low effort for standard work and medium effort for smart work.
- **balanced** uses the table above.
- **quality** uses Opus or Astra for smart work. It may increase cost.

Set `Model policy:` in `commands.md` to change the policy; the `model_tiers` key of `SKYWRIGHTS_INTERNAL` assigns a model ID to a tier. SKYWRIGHTS_MODELS has highest precedence for individual roles. Explicit IDs leave effort to the provider. The legacy role value default removes the explicit model flag and delegates selection to the role or provider. Avoid this option when exact selection matters. Explicit inventories disallow default.

~~~sh
export SKYWRIGHTS_LAUNCHER=codex
# Model policy: balanced   (in commands.md)
export SKYWRIGHTS_INTERNAL='{"available_models":"gpt-6-luna,gpt-6.2-sol"}'
skywrights retro --models
~~~

Role keys are builder, tester, reviewer, scout, web, planner, plan-reviewer, architect, designer, po, advisor, lens, skeptic and decider. The legacy decider override still covers planning and decision roles without a more specific override.

## Discovery and recovery

An explicit `available_models` inventory is authoritative. Otherwise Codex reads its local models_cache.json under CODEX_HOME or ~/.codex when present. It selects the highest numeric version within each requested family that supports the effort. Refresh stale catalogs through the provider. With no catalog it requests the shipped IDs. Claude uses provider aliases. An unverified inventory means account availability is unknown. No model is called just to check access. Unsupported assignments stop execution without switching to a more expensive family.

For manual delegation the installed skills use the same preview. With the subagent launcher set `model_provider` in `SKYWRIGHTS_INTERNAL` to codex or claude. For another host supply all three tier mappings and launch the requested agents through that host.

~~~sh
export SKYWRIGHTS_LAUNCHER=subagent
export SKYWRIGHTS_INTERNAL='{"model_provider":"other","model_tiers":"lightweight=small,standard=medium,smart=large"}'
skywrights retro --models
~~~

Preserve the same launcher, policy and model assignments when resuming a new approved run. If a catalog changes, restore the original inventory or review a new run. Pending native handoffs include provider, tier, model and effort. The host must honor those instructions. Skywrights cannot enforce the actual execution of an external agent.

Optional `model_escalation` set to `advisor` requests read-only advice after a second failed verification round when the consultation budget permits. The builder retains responsibility. Existing retry limits and approval stops still apply. The default is off.

## Inspect the results

Use skywrights retro export --format markdown or --format json. Assignment records distinguish the requested model from the provider-reported model. Unknown means the provider supplied no usable identity. Custom identifiers are masked in public reports. Handoffs report assignment only. Duration, tokens and cost in USD appear when measured or reported. Missing values are unknown. No price is inferred.
