# Skills

Third-party skills are copied unchanged and pinned to a commit. All are MIT licensed (see `licenses/`).
`ticket-to-green` is Ozka's own.
Read a skill before adding or updating it: its text becomes instructions that Ozka follows.

| Skill | Used by | When | Source |
|---|---|---|---|
| ponytail | main | always | [DietrichGebert/ponytail](https://github.com/DietrichGebert/ponytail) @ c01848810e99 |
| ponytail-review | reviewer | always | same |
| systematic-debugging | main | bugs and failing tests | [obra/superpowers](https://github.com/obra/superpowers) @ 522986dabe61 |
| test-driven-development | main | features and fixes | same |
| verification-before-completion | main | before finishing | same |
| code-simplification | main | refactoring | [addyosmani/agent-skills](https://github.com/addyosmani/agent-skills) @ 702dac3bb228 |
| security-and-hardening | main | untrusted input, auth, secrets | same |
| ticket-to-green | main | a ticket, or a failing CI build | this repository |

`always/` skills are part of the system prompt. For `on-demand/` skills the model sees only the name
and description, and reads the rest when a task matches. To add one, drop its folder in `on-demand/`.

Left out of systematic-debugging: `find-polluter.sh` and `condition-based-waiting-example.ts`.
