#!/bin/bash
# Gate A: the M5-08.4 key/token patterns on the release commit (whole history and tracked tree). Prints counts only, never a match.
cd "$(dirname "$0")/repo" || exit 1
declare -a NAMES=(aws_key private_key sa_json anthropic github google_api slack openai_style)
declare -a PATS=('AKIA[0-9A-Z]{16}' '-----BEGIN (RSA |EC |OPENSSH )?PRIVATE KEY' '"type": *"service_account"' 'sk-ant-[A-Za-z0-9_-]{20,}' 'ghp_[A-Za-z0-9]{36}' 'AIza[0-9A-Za-z_-]{35}' 'xox[baprs]-[0-9A-Za-z-]{10,}' 'sk-[A-Za-z0-9]{32,}')
echo "commit $(git rev-parse HEAD)"
for i in "${!PATS[@]}"; do
  tree=$(git grep -I -c -E -e "${PATS[$i]}" HEAD -- . 2>/dev/null | wc -l | tr -d ' ')
  hist=$(git log --all -p --no-color 2>/dev/null | grep -c -E -e "${PATS[$i]}")
  echo "${NAMES[$i]} tree_files=$tree history_lines=$hist"
done
echo "credential_files_tracked=$(git ls-files | grep -c -E '(^|/)(\.env|credentials\.json)$|\.pem$|service.*account.*\.json$')"
echo "credential_files_ever=$(git log --all --name-only --format= | sort -u | grep -c -E '(^|/)(\.env|credentials\.json)$|\.pem$|service.*account.*\.json$')"
echo "gmail_tree_files=$(git grep -I -l -E '[A-Za-z0-9._%+-]+@gmail\.com' HEAD -- . | wc -l | tr -d ' ')"
echo "licensed_tables_tracked=$(git ls-files | grep -c -i -E 'ibes|compustat|crsp' )"
git ls-files | grep -i -E 'ibes|compustat|crsp'
