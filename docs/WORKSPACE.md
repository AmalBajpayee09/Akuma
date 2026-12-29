# Dependency-aware checkouts

Run these checks only with clean disposable source trees and reviewed toolchain images. Build the images once using your own dependency mirrors and locks. Never put registry credentials, Docker sockets or user home directories in the image or checkout. The runner excludes several common credential files but cannot identify every secret. Image provisioning is separate from offline test execution.

    akuma workspace ./repo --profile go --image golang:1.23.12-bookworm --out result.json
    akuma workspace ./repo --profile maven --image team-java:local
    akuma workspace ./repo --profile python --image team-python:local

Every image needs /bin/sh and cp. The test process runs as UID 65534 with no network and a read-only source mount. Temporary working files and dependency copies use a disposable writable tmpfs. Supply --memory in MiB and --timeout in seconds. The defaults are 4096 and 900. Snapshot limits are 200,000 files and 2 GB. Test reports include the image ID, source fingerprint, exit code and summary indicators. Build scripts can report misleading success. Inspect the native tool results before relying on a pass.

| Profile | Image preparation |
| --- | --- |
| python | Install Python and pytest. Preinstall dependencies or place reviewed wheels at /opt/akuma/wheels with fully hashed requirements.txt in the checkout. |
| node | Supply Node, npm and locked workspace dependencies under /opt/akuma/node_modules. Workspace symlinks must resolve inside the container. Runs npm workspace test scripts. |
| go | Provide Go and a compatible vendor tree in the checkout. |
| maven | Supply Maven, JDK and the offline local repository including plugins at /opt/akuma/home/.m2/repository. |
| gradle | Supply Gradle, JDK and compatible caches in /opt/akuma/home/.gradle. |
| kubernetes | Use a matching Go image and the official vendored workspace. Include staging modules. |
| vscode | Use the matching root lockfile and containers/upstream Dockerfile. Transpile core sources and run test-node. |

The pinned public benchmark in scripts/whole.py needs internet for the initial checkout and image preparation. It uses no personal credentials. It does not provision clusters, Electron desktop UI, browser or operating system matrices. The offline mode cannot replace integration services required by some suites.

The Offline dependency profiles workflow builds four disposable sample images with public dependencies and checks that both good tests and intentionally failing tests are detected offline. See scripts/dependencies_live.py for the image layouts. Private registry login and proprietary dependencies remain the image builder's responsibility.

The Kubernetes benchmark uses a fresh anonymous Docker volume at /var/tmp for Go compilation and cache files on the disposable Actions runner. It can consume substantial disk space. Use a dedicated disposable host with storage limits for this benchmark. The regular CLI keeps its memory-backed scratch area.

The pinned VS Code benchmark follows the upstream UTF-8 fixture build step. Its ID tests require a non-loopback hardware address. This public benchmark and the service-backed Kubernetes benchmark use a temporary internal Docker bridge in isolated gateway mode with no other participants, no default route and loopback DNS. Use a disposable Docker host that supports this mode. The workspace CLI and other profiles retain network=none. The two modes can yield different identity test results.

### Service-backed public benchmarks

On an empty disposable Linux Docker host, install the checkout and run either command.

    python scripts/whole.py kubernetes --services
    python scripts/whole.py vscode --services

The first prepares etcd 3.5.16 alongside Go for tests that launch their own data store. It runs the root and staging packages with a five-minute per-package timeout and a 45-minute total budget. The JSON report lists observed package outcomes. A truncated log or timeout indicates partial coverage. This does not provision a production cluster.

The second starts the pinned Electron test harness in a virtual display. It needs additional image downloads and uses a private shared-memory segment. Electron's inner sandbox is disabled inside this disposable non-root, isolated Docker job. Run only these pinned fixtures on a dedicated machine without user data. This is independent of the Node-only results and does not include the entire extension marketplace.

### Private npm dependencies

The registry rehearsal in scripts/registry_live.py provisions a disposable authenticated npm server on loopback inside the builder. It checks that an anonymous request receives HTTP 401, fetches a sample package using a BuildKit secret and copies only node_modules into the runtime image. Tests run offline after the secret has been deleted. This covers the authentication boundary with a controlled registry. Your organization's proxy, CA bundle, SSO and package policies require separate validation.

Use a short-lived read-only credential and Docker BuildKit secret mounts when preparing your own image. Keep credentials outside the build context. Do not put tokens in build arguments, environment layers or repository files. Review lockfile provenance and lifecycle scripts before preparing the image.

For the pinned Kubernetes benchmark only, the image restores public .key and .pem fixtures under testdata and fixtures from verified upstream blobs. This does not change the CLI credential filters. The service-backed runner condenses verbose Go output in the container, preserving the producer exit code. Inspect stream_complete, observed_counts, packages and failure_context in kubernetes.json. Package summaries do not count packages without tests. A full command can still fail when a test needs cluster resources or privileged node services.

    python scripts/whole.py kubernetes --services --remaining

This continuation is specific to the pinned checkout and the last visible test/list package of run 52562015656. It builds kubeadm locally, rechecks its CLI package, then checks the root packages from test/list onward and all staging modules. It fails closed if the checkpoint cannot be found. The two runs can overlap. Do not add their totals or report the continuation as a full pass.

### Focused service diagnostics

    python scripts/whole.py kubernetes --services --remaining --focused

This mode runs the kubeadm CLI, API extensions integration and webhook
authorizer packages serially. The Go test timeout is 15 minutes per package
in this mode only. The 45-minute overall limit still applies. The report
requires all three package names and a complete stream. Its interruptions map
identifies observed Go timeouts and missing default routes associated with an
invalid bind address. These packages remain failures. A false outer timeout
flag does not exclude a Go timeout. The Docker network has no default route.
