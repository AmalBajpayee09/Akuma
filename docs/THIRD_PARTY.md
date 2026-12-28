# Design references
Fetched README and license metadata at these revisions. Labels reflect GitHub detection only.
No source copied. Agentless informs regression separation, testmon selection stays deferred,
and the core uses AST instead of adding parser bindings. Full license review pending.
- [HypothesisWorks/hypothesis](https://github.com/HypothesisWorks/hypothesis/tree/9e779bb67ffb27380b603308a40ef623015f1956) NOASSERTION
- [OpenAutoCoder/Agentless](https://github.com/OpenAutoCoder/Agentless/tree/5ce5888b9f149beaace393957a55ea8ee46c9f71) MIT
- [OpenHands/OpenHands](https://github.com/OpenHands/OpenHands/tree/0451ea0a9d616bdd23297fc439e4b4eed999dc8a) MIT
- [SWE-agent/mini-swe-agent](https://github.com/SWE-agent/mini-swe-agent/tree/eea7bc9f9c5eed05a176203c4eb8734c95d26e1e) MIT
- [SWE-bench/SWE-bench](https://github.com/SWE-bench/SWE-bench/tree/02e7a74ffd0b707aab73d203fe87bdc7c76afc8e) MIT
- [boxed/mutmut](https://github.com/boxed/mutmut/tree/cf92979094918cac88202565eeaad80998c3bfeb) BSD-3-Clause
- [browser-use/browser-use](https://github.com/browser-use/browser-use/tree/fb2d8d0d31b2ad1203c291c9f304a53e833d360f) MIT
- [browserbase/stagehand](https://github.com/browserbase/stagehand/tree/5ef2e6f9e0c6c75802906b54dc4941282f53a3ef) MIT
- [fastapi/fastapi](https://github.com/fastapi/fastapi/tree/044cfc3faf3971801c58307293f4481c146ac3de) MIT
- [fastapi/typer](https://github.com/fastapi/typer/tree/555dd7d11dc4c200f1572481d8199f1315092edc) MIT
- [keploy/keploy](https://github.com/keploy/keploy/tree/973689ec357402a8873e8c4517986294d9e933a7) Apache-2.0
- [microsoft/debug-gym](https://github.com/microsoft/debug-gym/tree/1475ccb3d295e3923fe8a729771e02abb1a5eb15) MIT
- [microsoft/debugpy](https://github.com/microsoft/debugpy/tree/b09d0bd40cc36ec9f84267cca91da17605aeb69c) NOASSERTION
- [microsoft/playwright](https://github.com/microsoft/playwright/tree/854ed017757ddb4c8f064fbc8360e1f6e2c8921e) Apache-2.0
- [modelcontextprotocol/python-sdk](https://github.com/modelcontextprotocol/python-sdk/tree/528341bdd3b0a60b68823050865b18243e6c49ac) MIT
- [ollama/ollama](https://github.com/ollama/ollama/tree/6f1fe30200629b1fe58bd3307e698ba2cfef65da) MIT
- [oursky/skytest-agent](https://github.com/oursky/skytest-agent/tree/8a57f3b14297a781f561a225abc5f37a8f1d60b1) MIT
- [qodo-ai/qodo-cover](https://github.com/qodo-ai/qodo-cover/tree/adcf55baba40e8fbf8a84e68b70d08bef1e2b9c9) AGPL-3.0
- [schemathesis/schemathesis](https://github.com/schemathesis/schemathesis/tree/cd78fd2586511d88638afd4a77b0c8be09806d2d) MIT
- [tarpas/pytest-testmon](https://github.com/tarpas/pytest-testmon/tree/415aa3dd74e3d1774fe0533922a62795d7e2342c) MIT
- [tree-sitter/py-tree-sitter](https://github.com/tree-sitter/py-tree-sitter/tree/3d308931cb856fc0451b7aea984a2c5af7fc2438) MIT

## Clean environment inventory
Direct dependencies use public APIs with no modifications. Typer and Click provide CLI parsing,
Pydantic validates schemas, pytest runs cases and coverage.py supplies JSON.
Keep upstream license and copyright notices when redistributing. This source tree
does not bundle these packages. License metadata below is provisional pending release review.

- [annotated-types 0.9.0](https://pypi.org/project/annotated-types/0.9.0/) MIT
- [click 8.2.1](https://pypi.org/project/click/8.2.1/) BSD-3-Clause
- [coverage 7.10.7](https://pypi.org/project/coverage/7.10.7/) Apache-2.0
- [iniconfig 2.3.1](https://pypi.org/project/iniconfig/2.3.1/) MIT
- [markdown-it-py 4.4.0](https://pypi.org/project/markdown-it-py/4.4.0/) MIT
- [mdurl 0.1.2](https://pypi.org/project/mdurl/0.1.2/) MIT
- [packaging 26.4](https://pypi.org/project/packaging/26.4/) Apache-2.0 OR BSD-2-Clause
- [pluggy 1.7.0](https://pypi.org/project/pluggy/1.7.0/) MIT
- [pydantic 2.13.4](https://pypi.org/project/pydantic/2.13.4/) MIT
- [pydantic_core 2.46.4](https://pypi.org/project/pydantic_core/2.46.4/) MIT
- [Pygments 2.21.1](https://pypi.org/project/Pygments/2.21.1/) BSD-2-Clause
- [pytest 9.2.0](https://pypi.org/project/pytest/9.2.0/) MIT
- [rich 15.0.0](https://pypi.org/project/rich/15.0.0/) MIT
- [shellingham 1.5.4](https://pypi.org/project/shellingham/1.5.4/) ISC License
- [typer 0.16.0](https://pypi.org/project/typer/0.16.0/) MIT
- [typing-inspection 0.4.5](https://pypi.org/project/typing-inspection/0.4.5/) MIT
- [typing_extensions 4.16.0](https://pypi.org/project/typing_extensions/4.16.0/) PSF-2.0

The optional browser fixture uses [Playwright Python 1.56.0](https://pypi.org/project/playwright/1.56.0/)
via its sync API. Tested with pyee 13.0.1, greenlet 3.5.6 and Chromium headless shell
build 1194. Browser executables and libraries are installed separately. No copies
or modifications distributed. Complete optional dependency notice review remains pending.

## Local interface dependencies

| Package | Version | License metadata | Public API used |
| --- | --- | --- | --- |
| [FastAPI](https://pypi.org/project/fastapi/0.141.1/) | 0.141.1 | MIT | HTTP routes and request schemas |
| [Uvicorn](https://pypi.org/project/uvicorn/0.38.0/) | 0.38.0 | BSD-3-Clause | Loopback ASGI server |
| [MCP](https://pypi.org/project/mcp/1.30.0/) | 1.30.0 | MIT | FastMCP and stdio client |
| [HTTPX](https://pypi.org/project/httpx/0.28.1/) | 0.28.1 | BSD-3-Clause | Transport and tests |

Unmodified dependencies installed via pip. Preserve applicable upstream notices
if distributing them. Metadata is not a completed redistribution review.

## Validation inputs

The owner approved MIT for original Akuma code. The [resolved Python inventory](DEPENDENCIES.md)
records installed notice digests. Dependencies are separately installed.
Redistributing container layers, Chromium or model weights is outside this package.

- [Boltons](https://github.com/mahmoud/boltons/tree/8a2a93d8213e1fa4da30c8167ab1a18caad17a17) is BSD-3-Clause. See its [license](https://github.com/mahmoud/boltons/blob/8a2a93d8213e1fa4da30c8167ab1a18caad17a17/LICENSE).
- [Humanize](https://github.com/python-humanize/humanize/tree/b95a05e9dcc3e75213e00468aff47c7aa9a8a00a) uses MIT at this revision. See its [license](https://github.com/python-humanize/humanize/blob/b95a05e9dcc3e75213e00468aff47c7aa9a8a00a/LICENCE).

The benchmark downloads selected original files into temporary directories and
checks their SHA-256 values. Akuma modifies only disposable copies during checks.
No upstream repository files, model weights or browser binaries are bundled.

## Larger validation inputs

[Jinja 3.1.6](https://github.com/pallets/jinja/tree/15206881c006c79667fe5154fe80c01c65410679)
and [Django 5.2.1](https://github.com/django/django/tree/bc833e8883db4a333a6485d91637b78c85e2b13b)
are BSD-licensed projects. Temporary test copies contain deliberate changes
described in [the validation report](RUNTIME_VALIDATION.md). Their files
are excluded from the Akuma distributions. MarkupSafe 3.0.2 is installed
separately inside the validation image. Keep applicable notices if redistributing
dependencies, container layers or third-party code.
