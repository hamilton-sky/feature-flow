#!/bin/sh
# Invoke from a trusted job with an isolated checkout. Use one positional argument
# per approved ticket ("01" "02") or Quick file ("ui/button label").
set -eu
: "${RUN_EXIT:?}" "${CI_RESULT_FILE:?}" "${CI_COMMIT_SHA:?}" "${BASELINE:?}"
: "${FEATURE:?}" "${DELIVERY_ID:?}" "${ATTEMPT:?}" "${STRATEGY:?}"
[ "$RUN_EXIT" = 0 ] && [ "$#" -gt 0 ] || exit 12

# The CLI checks producer stdout against the saved decision and job inputs.
case "$STRATEGY" in
    planned) flag=--ticket ;;
    direct) flag=--quick-file ;;
    *) exit 12 ;;
esac
# The loop iterates over the original arguments even as the option list grows.
for item do
    shift
    set -- "$@" "$flag=$item"
done
if [ "$STRATEGY" = planned ]; then
    set -- "$@" --approval "${APPROVED_DIGEST:?}"
fi
if [ "${OPEN_DRAFT:-0}" = 1 ]; then
    set -- "$@" --draft --repo "${REPO:?}" --head "${HEAD_BRANCH:?}" --base "${BASE_BRANCH:?}"
fi
exec feature-flow publish "$FEATURE" --delivery-id "$DELIVERY_ID" --attempt "$ATTEMPT" \
    --result "$CI_RESULT_FILE" --run-exit "$RUN_EXIT" --revision "$CI_COMMIT_SHA" --baseline "$BASELINE" "$@"
