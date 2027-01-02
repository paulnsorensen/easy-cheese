# /pasteurize — Investigation request

Read this file when you receive an investigation request from Affinage, Cheese, or Cook.
`SKILL.md` § Inputs defines the flags, the wiki hits, and the stop for `mode: investigate`.

An investigation request uses these fields:

| Field | Type | Required | Meaning |
| --- | --- | --- | --- |
| `source` | string | yes | The requesting skill, such as `affinage`. |
| `source_ref` | string | no | The pull request comment or finding identifier. |
| `symptom` | string | yes | The reported failure in one sentence. |
| `expect_exit` | integer | no | The exit code that shows the failure. |
| `expect_output` | string | no | A regular expression for the failure output. |
| `mode` | string | no | `investigate` or `fix`. The default is `fix`. |
