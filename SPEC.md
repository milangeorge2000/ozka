# Specification

What Ozka must do. Each requirement names the test that proves it. All tests are offline.

## Goal

A coding agent for one developer on a Mac, free to run, that makes small correct changes and never
does anything outside the project without asking.

**Not goals:** Linux or Windows, unattended merging or deploying, several users, a web interface.

## Requirements

### Agents
| ID | Requirement | Test |
|---|---|---|
| A1 | Only the main agent can edit files | `test_full_run_and_log`, `test_no_extra_editing_subagent` |
| A2 | Subagents get their own context and return only a report | `test_full_run_and_log` |
| A3 | Skills are offered by name, loaded on demand, and cannot be edited | `test_skills_are_offered_and_read_only` |
| A4 | Every input, output, tool call and delegation is logged in full | `test_full_run_and_log` |

### Safety
| ID | Requirement | Test |
|---|---|---|
| S1 | Commands have no network, and read and write nothing else in the home folder | `test_shell_is_contained` |
| S2 | Subagents' commands cannot change the project | `test_read_only_shell_cannot_edit` |
| S3 | Edits and commands wait for approval in a live session | `test_interactive_waits_for_approval` |
| S4 | With `--auto`, risky commands still ask | `test_auto_still_asks_before_risky_commands` |
| S5 | With `--auto`, plugin calls still ask unless the plugin lists them as safe | `test_plugin_calls_ask_even_with_auto` |
| S6 | Nothing can change git's settings or hooks | `test_git_settings_are_protected` |

### Plugins and tickets
| ID | Requirement | Test |
|---|---|---|
| P1 | No plugin loads unless the user names it. Project folders cannot supply one | `test_unknown_plugin` (names only) |
| P2 | Only the tools a plugin lists reach the model | `test_only_listed_tools_are_loaded` |
| P3 | A missing setting or unreachable server stops the start with a clear message | `test_basic_auth_and_variables`, `test_unreachable_server` |
| P4 | Ozka can push only a new, unshared branch, with only the files it names | `test_publish_branch`, `test_publish_branch_refuses` |
| P5 | From a ticket to a green build for the right commit, fixing a red one on the way | `test_ticket_to_green` |

P5's test scripts the model's choices, so it proves the plumbing. Whether a real model makes good
choices is measured by live runs, such as [this one](logs/20261230-ticket/SHOP-7.txt), not promised here.

### Terminal
| ID | Requirement | Test |
|---|---|---|
| T1 | Shows the folder, each edit as a diff, each command and the result | `test_session_shows_diff_and_result` |
| T2 | A failed request does not end the session | `test_session_survives_a_failed_turn` |
| T3 | Refuses to open the home folder | `test_command_line` |

## Limits

| Limit | Value |
|---|---|
| Model calls, main agent | 40, counted again after each approval or question |
| Model calls, each subagent run | 15 |
| Old tool calls trimmed / context summarized | 50k / 100k tokens |
| One command | 120 seconds |
| Rounds of fixing a failed build | 3 (an instruction to the model, not enforced) |

## Known gaps

- The loop ends when the model says it is done. No separate grader checks the work.
- In the [last hard run](logs/20261229-131148/summary.txt), all three multi-file tasks failed: two on
  one wrong detail each, one on API timeouts.
