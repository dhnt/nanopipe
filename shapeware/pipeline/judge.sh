#!/bin/sh
# judge.sh MODE BIN_DIR [CANDIDATE_CMD]: run this folder's contract with the
# conform judge. MODE is test, cert or mutate. BIN_DIR holds the `nanopipe`
# launcher written by the build step. Every run gets an empty NANOPIPE_HOME,
# a throwaway HOME and TMPDIR, and none of the caller's profile overrides.
# MUTATE_ARGS passes extra flags to `conform mutate` (a bashy whose conform
# has them can shard: MUTATE_ARGS='--shards 4 --shard 0' MUTATE_TAG=shard0).
set -eu

mode=$1
bin=$2
here=$(pwd -P)
name=$(basename "$here")
impl=${IMPL:-$(cat .shapeware/impl)}
contract=$here/CONTRACT.md
runner=${BASHY:-bashy}
scratch=$(mktemp -d "${TMPDIR:-/tmp}/shapeware-$name.XXXXXXXX")
cleanup() {
    chmod -R u+w "$scratch" 2>/dev/null || true
    rm -rf "$scratch"
}
trap cleanup EXIT
cp -R examples "$scratch/"
mkdir "$scratch/user" "$scratch/tmp"

# CONFORM names a standalone conform binary; the default is `bashy conform`.
judge() {
    if [ -n "${CONFORM:-}" ]; then
        set -- "$CONFORM" "$@"
    else
        set -- "$runner" conform "$@"
    fi
    env -i PATH="$bin:$PATH" HOME="$scratch/user" TMPDIR="$scratch/tmp" \
        NANOPIPE_HOME="$scratch/np" IMPL="$impl" BASHY_HINTS=off "$@"
}
reset='rm -rf "$NANOPIPE_HOME"'

case "$mode" in
    test)
        judge run "$contract" --path "$bin" --dir "$scratch" --timeout 120s --reset-cmd "$reset"
        ;;
    cert)
        reference=$bin/nanopipe
        mkdir -p evidence
        judge cert --contract "$contract" --reference-cmd "$reference" \
            --candidate-cmd "${3:-$reference}" --bin nanopipe --runs 3 \
            --dir "$scratch" --timeout 120s --reset-cmd "$reset" \
            --out "evidence/$name-cert.json"
        if ! jq -e '.baseline.noisy == []' "evidence/$name-cert.json" >/dev/null; then
            echo "noisy reference assertions: see evidence/$name-cert.json" >&2
            exit 1
        fi
        ;;
    mutate)
        mkdir -p evidence
        result=0
        log=evidence/$name-mutate${MUTATE_TAG:+-$MUTATE_TAG}.log
        # shellcheck disable=SC2086
        judge mutate "$contract" --path "$bin" --dir "$scratch" --timeout 120s \
            --reset-cmd "$reset" ${MUTATE_ARGS:-} > "$log" 2>&1 || result=$?
        cat "$log"
        exit "$result"
        ;;
    *)
        echo "unknown judge mode: $mode" >&2
        exit 2
        ;;
esac
