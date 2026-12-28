# Repeat the isolated checks

On a disposable Linux machine with Docker, cgroup v2 and Python 3.12, install
Akuma in a fresh environment. Start Ollama 0.11.10 on loopback port 11434.
The host needs network access for downloads. Target containers run offline.

    python -m pip install .
    docker build -t akuma-runner:local containers
    python scripts/isolation.py
    ollama pull qwen2.5-coder:1.5b
    python scripts/live_model.py
    python scripts/https_model.py
    python scripts/upstream.py
    python scripts/linked.py
    python scripts/scale.py

The live model script executes the trusted bundled fixture locally. The upstream
script downloads only the files listed in [the case definitions](../scripts/upstream.py)
at fixed pre-fix commits and validates their SHA-256 values before testing in Docker.
The Actions workflow checks the Q4_K_M model digest. It fails on model drift.
Docker checks cover UID/GID 65534, dropped capabilities, no privilege escalation,
loopback only, read-only root and input, missing Docker socket and Git metadata,
writable scratch, one CPU, 512 MiB, 96 processes and cleanup after a timeout.

## Scope

The two cases were selected using known historical fixes. No mutations were
introduced. The model receives one failing example and permitted comparison
edits. It can choose again after rejection, up to three attempts by default.
It receives neither the upstream fix nor the held-out expectations. Each case
includes three new public examples and three separate challenge inputs.
Boltons adds its historical strutils tests. Humanize uses independent examples
because its legacy suite depends on Python 2. These are targeted checks on
selected modules. They do not measure blind bug discovery or full-suite accuracy.

For a different reviewed snapshot, follow the manifest format in prepare().

    akuma run --repo INPUT --docker --mode repair --spec EXTERNAL.json --provider ollama --model qwen2.5-coder:1.5b

Use a 40-character lowercase Git revision, hashes mapping every indexed path
to SHA-256, a reproduction object with integer argument and string expected,
and exactly three held_out objects of the same shape with distinct inputs.
Use a direct import and a simple equality assertion. By default one comparison
is edited per target. For up to two further modules, add an additional array of
objects with reproduction, held_out and optional observe ("value" or "type").
Type observation compares the name of the return type. The total search is
limited to 36 combinations. All files are checked in the same scratch run.

Alternatively, set follow_call to true for one public function directly returning
an imported helper call. The caller has one parameter. The call passes this
parameter and an integer constant. The candidate swaps these two positional
arguments and changes one comparison in the helper. scripts/linked.py is a
synthetic integration test for this case. Dynamic dispatch, free-form rewrites
and arbitrary call graphs are outside this contract.

## Model-free Docker replay

    akuma capsule export --run-id RUN_ID --out proof.zip
    akuma capsule replay proof.zip --repo INPUT --docker --spec EXTERNAL.json

Retain the exact snapshot, external specification and local Docker image.
Replay checks revision, source hashes, specification digest, budget and image ID.
It reconstructs allowed diffs, requires an exact match and reruns the baseline,
reproduction, regression and challenge. Rejected proposals are evidence only.
Inspect archives and diffs before sharing. See [security notes](../SECURITY.md).

## Larger controlled cases

[Runtime evidence](https://github.com/AmalBajpayee09/Akuma/actions/runs/52362034683)
from 3154037 and [recorded JSON](scale-results.json) cover the following pinned projects. Each row includes a rejected
first proposal, a successful second attempt and a second model-free Docker run.
Challenge totals include the original regression tests.

| Project | Controlled fault | Initial failures | Regression | With challenge |
| --- | --- | --- | --- | --- |
| [Jinja 3.1.6](https://github.com/pallets/jinja/tree/15206881c006c79667fe5154fe80c01c65410679) | File size unit and cache disabling in two modules | 3 | 453/453 | 459/459 |
| [Django 5.2.1](https://github.com/django/django/tree/bc833e8883db4a333a6485d91637b78c85e2b13b) | Word count comparison in lorem ipsum | 6 | 47/47 | 50/50 |

The benchmark clones the tagged repositories, verifies the Git tips, reads files
from the pinned objects and seeds the documented faults in temporary copies.
Jinja includes its Python package and four test modules. Django covers selected
utility modules and three test modules. These are partial suites. The tests
assess recovery from known faults and do not establish detection accuracy.

The OpenAI-compatible adapter also ran over HTTPS against the hosted Ollama
process. scripts/https_model.py creates a temporary TLS certificate and bearer
token for a loopback gateway. This checks the live chat protocol without
contacting an external vendor or keeping the service running.

## Observed results on f719dc8

[Linux job](https://github.com/AmalBajpayee09/Akuma/actions/runs/52359012679/job/161945820962)
and [machine-readable output](runtime-results.json). All four container checks,
timeout cleanup and the live fixture passed. Each historical case failed on
one example twice before repair. Challenge totals include the regression suite.

| Case | Attempts | Regression | With challenge | Observed change |
| --- | --- | --- | --- | --- |
| [Boltons](https://github.com/mahmoud/boltons/blob/8a2a93d8213e1fa4da30c8167ab1a18caad17a17/boltons/strutils.py#L565) | 1 | 19/19 | 22/22 | At 1024 bytes use the next unit, replacing <= with < |
| [Humanize](https://github.com/python-humanize/humanize/blob/b95a05e9dcc3e75213e00468aff47c7aa9a8a00a/humanize/time.py#L90) | 2 | 3/3 | 6/6 | Reject line 88, include 3600 in the hour range on line 90 |

The Python suite also passed on [Windows](https://github.com/AmalBajpayee09/Akuma/actions/runs/52359012679/job/161945821523)
and [Linux](https://github.com/AmalBajpayee09/Akuma/actions/runs/52359012563).
These results cover a narrow developer preview. They do not establish safe
operation on arbitrary hostile repositories or readiness for public hosting.
