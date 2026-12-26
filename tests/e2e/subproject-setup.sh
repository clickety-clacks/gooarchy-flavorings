#!/usr/bin/env bash
# On a submission client, supply a fresh directory for the generated projects.
# Run the installed project's generated harness using its documented guest route.
set -euo pipefail
root=$(cd -- "$(dirname -- "$0")/../.." && pwd)
destination=${1:?Usage: subproject-setup.sh NEW_DIRECTORY}
mkdir -- "$destination"
cd -- "$destination"

# The contributor build prepares the root and each committed component.
git clone --quiet --no-checkout "$root" checkout
git -C checkout checkout --quiet --detach "$(git -C "$root" rev-parse HEAD)"
component='components/sample component'
entry="$component/tests/e2e/run"
mkdir -p "checkout/$component/tests/e2e"
cat > "checkout/$entry" <<'NATIVE'
#!/bin/sh
set -eu
test "$0" -ef './components/sample component/tests/e2e/run'
test "$#" -eq 0
test -f Makefile
printf '%s\n' 'PASS discovered component command and arguments' > "$ORG_E2E_WORK/component-result"
NATIVE
chmod +x "checkout/$entry"
git -C checkout add -- "$entry"
git -C checkout -c user.name=Fixture -c user.email=fixture@example.invalid \
    commit --quiet -m 'Declare a component journey'

build_status=0
env -u FLAVORINGS_REVISION -u GOOARCHY_TEST_IMAGE -u GOOARCHY_VM_IMAGE_SHA256 \
    -u PYTHONDONTWRITEBYTECODE -u PYTHONPYCACHEPREFIX make -C checkout test || build_status=$?
test -x checkout/org-e2e/run
test -f checkout/org-e2e/journey.sh
git -C checkout status --porcelain --untracked-files=all > checkout-status

# Exercise the generated adapter with the same work-directory inputs as the guest.
generated="checkout/$component/org-e2e"
test -x "$generated/run"
mkdir component-work
cp "$generated/native-input.tar" component-work/
(cd component-work && ORG_E2E_WORK="$PWD" ORG_E2E_INPUTS="$PWD/inputs" \
    ORG_E2E_PLATFORM=linux bash "../$generated/journey.sh")
grep -Fx 'PASS discovered component command and arguments' component-work/component-result

printf '\n# Local checkout journey edit.\n' >> checkout/org-e2e/journey.sh
cp checkout/org-e2e/journey.sh checkout-journey.sh
env -u FLAVORINGS_REVISION checkout/tools/setup-subproject
cmp checkout-journey.sh checkout/org-e2e/journey.sh
tar -xOf checkout/org-e2e/native-input.tar invoke > installed-invoke
grep -Fq -- "${GOOARCHY_TEST_IMAGE:?Supply the test image filename}" installed-invoke
grep -Fq -- "${GOOARCHY_VM_IMAGE_SHA256:?Supply the image checksum}" installed-invoke

setup="$root/tools/setup-subproject"
installed=components/desktop/org-e2e
revision=$(git -C "$root" rev-parse "${FLAVORINGS_REVISION:-HEAD}^{commit}")
FLAVORINGS_REVISION="$revision" "$setup" components/desktop
test -x "$installed/run"

# Compare the complete staged source with the selected Git revision.
source_hash=$(git -C "$root" archive --format=tar "$revision" | sha256sum)
staged_hash=$(tar -xOf "$installed/native-input.tar" source.tar | sha256sum)
test "$staged_hash" = "$source_hash"

printf '\n# Keep this project-specific edit.\n' >> "$installed/journey.sh"
cp "$installed/journey.sh" original-journey.sh
FLAVORINGS_REVISION="$revision" "$setup" components/desktop
cmp original-journey.sh "$installed/journey.sh"

# Run the generated native adapter in its disposable working directory.
# The command checks both its source tree and the argument boundaries.
native=components/custom/org-e2e
env -u FLAVORINGS_REVISION "$setup" components/custom -- sh -eu -c '
    test -f README.md
    test "$#" -eq 3
    test "$1" = "two words"
    test -z "$2"
    test "$3" = "literal;*"
    printf "%s\n" "PASS custom native command"
' check 'two words' '' 'literal;*'
test -x "$native/run"
native=$(cd "$native" && pwd)
(cd "$native" && ORG_E2E_WORK="$native" ORG_E2E_INPUTS="$native/inputs" ORG_E2E_PLATFORM=linux bash ./journey.sh)
printf 'Installed journey staged from %s in %s/%s\n' "$revision" "$PWD" "$installed"

cat checkout-status
[[ ! -s checkout-status ]]
exit "$build_status"
