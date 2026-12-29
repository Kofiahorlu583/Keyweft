// Commands shown on the landing page and the Integrations page. Keyweft is not
// published to PyPI yet, so the snippets install it from its GitHub repository.

export const INSTALL = `pip install "git+https://github.com/Kofiahorlu583/Keyweft.git#subdirectory=backend"`

export const CLI_USAGE = `keyweft scan . --fail-on high
keyweft scan ./service --format json --strict > keyweft.json`

export const GHA = `name: Config drift
on: [pull_request]
jobs:
  keyweft:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with: { python-version: "3.12" }
      # Not on PyPI yet: install from your copy of the Keyweft repository.
      - run: pip install "git+https://github.com/Kofiahorlu583/Keyweft.git#subdirectory=backend"
      - run: keyweft scan . --fail-on high`

export const GITLAB = `keyweft:
  image: python:3.12-slim
  script:
    - pip install "git+https://github.com/Kofiahorlu583/Keyweft.git#subdirectory=backend"
    - keyweft scan . --fail-on high --format json > keyweft.json
  artifacts:
    when: always
    paths: [keyweft.json]`
