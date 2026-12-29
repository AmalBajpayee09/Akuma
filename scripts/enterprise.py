"""Service-backed integration checks for pinned disposable benchmark hosts."""

import re
import subprocess

KUBE_IMAGE = """FROM registry.k8s.io/etcd:3.5.16-0 AS server
FROM golang:1.23.12-bookworm
COPY --from=server /usr/local/bin/etcd /usr/local/bin/etcd
RUN etcd --version
COPY public-fixtures/ /opt/public-fixtures/
"""

DESKTOP_IMAGE = """FROM akuma-vscode:local
USER root
RUN apt-get update && apt-get install -y --no-install-recommends xvfb xauth libgtk-3-0 libasound2 libnss3 libgbm1 libxss1 libxtst6 libdrm2 libxkbcommon0 libx11-xcb1 fonts-liberation && rm -rf /var/lib/apt/lists/*
RUN node /opt/akuma/node_modules/electron/install.js
RUN npm_config_disturl=https://electronjs.org/headers npm_config_runtime=electron npm_config_target=32.2.6 npm_config_build_from_source=true npm rebuild @vscode/sqlite3 --foreground-scripts
USER 65534:65534
"""


def prepare(profile, folder, public_fixtures):
    image = f"akuma-{profile}:services"
    recipe = KUBE_IMAGE if profile == "kubernetes" else DESKTOP_IMAGE
    work = folder / "empty"
    work.mkdir()
    if profile == "kubernetes":
        fixtures = work / "public-fixtures"
        fixtures.mkdir()
        for name, data in public_fixtures.items():
            path = fixtures / name
            if not path.resolve().is_relative_to(fixtures):
                raise ValueError("fixture path")
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
    subprocess.run(
        ["docker", "build", "-f", "-", "-t", image, str(work)],
        input=recipe.encode(),
        check=True,
        timeout=420,
    )
    return image


FOCUS = (
    "k8s.io/kubernetes/cmd/kubeadm/test/cmd",
    "k8s.io/apiextensions-apiserver/test/integration",
    "k8s.io/apiserver/plugin/pkg/authorizer/webhook",
)


def configure(argv, profile, remaining=False, focused=False):
    if focused and (not remaining or profile != "kubernetes"):
        raise ValueError("focused checks require Kubernetes continuation")
    if profile == "kubernetes":
        # Upstream's integration framework starts local etcd for each suite.
        argv[-1] = (
            argv[-1]
            .replace("set -- ./...", "etcd --version\nset -- ./...")
            .replace("-timeout=120s", "-timeout=300s")
        )
        if remaining:
            argv[-1] = argv[-1].replace(
                "set -- ./...",
                """export KUBEADM_PATH=/var/tmp/kubeadm
# Match hack/lib/version.sh at the verified v1.32.0 release.
built=$(date -u +%Y-%m-%dT%H:%M:%SZ)
flags=""
for pkg in k8s.io/client-go/pkg/version k8s.io/component-base/version; do
    flags="$flags -X $pkg.gitVersion=v1.32.0 -X $pkg.gitMajor=1 -X $pkg.gitMinor=32"
    flags="$flags -X $pkg.gitCommit=70d3cc986aa8221cd1dfb1121852688902d3bf53 -X $pkg.gitTreeState=archive -X $pkg.buildDate=$built"
done
go build -mod=vendor -p 4 -ldflags "$flags" -o "$KUBEADM_PATH" ./cmd/kubeadm
test "$("$KUBEADM_PATH" version -o short)" = v1.32.0
# The staging API extension packages expect an already listening server.
export KUBE_INTEGRATION_ETCD_URL=http://127.0.0.1:2379
etcd --data-dir=/var/tmp/akuma-etcd --listen-client-urls="$KUBE_INTEGRATION_ETCD_URL" --advertise-client-urls="$KUBE_INTEGRATION_ETCD_URL" --log-level=error &
server=$!
trap 'kill "$server" 2>/dev/null || true' EXIT
curl --noproxy '*' -fsS --retry-connrefused --retry 10 --retry-delay 1 --max-time 3 "$KUBE_INTEGRATION_ETCD_URL/health" > /work/health
grep -Eq '"health":[[:space:]]*"?true' /work/health
echo "Verified kubeadm v1.32.0 and local etcd"
go list -mod=vendor ./... >/work/root-packages
set -- ./cmd/kubeadm/test/cmd
while read -r pkg; do
    case "$pkg" in
        k8s.io/kubernetes/test/list) started=yes ;;
    esac
    if [ "${started:-}" = yes ]; then set -- "$@" "$pkg"; fi
done </work/root-packages
test "${started:-}" = yes""",
            )
        if focused:
            # Keep the service setup but select only the previously failing packages.
            setup, marker, rest = argv[-1].partition("go list -mod=vendor")
            _, test, args = rest.partition("go test ")
            if not marker or not test:
                raise ValueError("missing continuation command")
            argv[-1] = (
                setup
                + "set -- "
                + " ".join(FOCUS)
                + "\ngo test "
                + args.replace("-p 4", "-p 1").replace("-timeout=300s", "-timeout=900s")
            )
        argv[-1] = compact(argv[-1])
        return
    # Only the pinned, disposable Docker job runs the desktop test binary.
    argv[-1] = argv[-1].replace(
        "npm run test-node -- --reporter dot",
        """xvfb-run -a /opt/akuma/node_modules/electron/dist/electron test/unit/electron/index.js --disable-dev-shm-usage --no-sandbox --disable-gpu --reporter dot --crash-reporter-directory=/work/crashes""",
    )
    argv.remove("--ipc=none")
    argv.insert(argv.index("--workdir=/work"), "--shm-size=256m")


def interruptions(log):
    """Classify runner limitations without converting failures to passes."""
    issues = {}
    for line in log.splitlines():
        if not line.startswith("DETAIL k8s.io/"):
            continue
        name, _, detail = line[7:].partition(" ")
        if "panic: test timed out after" in detail:
            issues[name] = "go-test-timeout"
        elif "no default routes found" in detail and "cannot use" in detail:
            issues[name] = "no-default-route"
    return issues


def packages(log):
    rows = {}
    for line in log.splitlines():
        match = re.match(r"^(ok|FAIL)[ \t]+(k8s\.io/[^\s]+)(.*)$", line)
        if match:
            state, name, extra = match.groups()
            rows[name] = (
                "pass"
                if state == "ok"
                else "build"
                if "[build failed]" in extra
                else "failed"
            )
    return rows


# Keep package summaries and a bounded list of failed test names before
# the host applies its 6 MB log limit. Preserve the producer exit status.
def compact(command):
    prefix, sep, args = command.partition("go test ")
    if not sep:
        raise ValueError("missing Go command")
    return (
        prefix
        + """
if [ -d /opt/public-fixtures ]; then cp -R /opt/public-fixtures/. /work/tree/; fi
{ rc=0; go test """
        + args.rstrip()
        + r""" 2>&1 || rc=$?; printf '%s' "$rc" >/work/exit; } |
awk '
/^(ok|FAIL|[?])[[:space:]]+k8s[.]io\// {
    print substr($0,1,500)
    if ($1=="FAIL") {print "DETAIL " $2 " " tests " " interruption " " detail " " reason}
    tests=""; reason=""; detail=""; interruption=""; route=0; next
}
/^panic: test timed out after/ {interruption=substr($0,1,80)}
/no default routes found/ {route=1}
/cannot use .*0[.]0[.]0[.]0.*bind address/ {
    if (route && !interruption) interruption="no default routes found, cannot use unspecified bind address"
}
/^--- FAIL: / {if(length(tests)<260) tests=tests " " substr($3,1,100)}
/^[[:space:]]+[^ ]+[.]go:[0-9]+:|^panic:|^fatal error:|^[[:space:]]*stderr / {
    if (length(detail)<380) detail=detail " " substr($0,1,260)
}
/no such file|connection refused|permission denied|no space left|panic:|timed out|not found|cannot assign requested address|read-only file system/ {
    if (!reason) reason=substr($0,1,180)
}
END {print "AKUMA_PACKAGE_STREAM_END"}
'
exit "$(cat /work/exit)"
"""
    )
