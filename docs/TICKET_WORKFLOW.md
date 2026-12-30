# From a ticket to a green build

    cd path/to/project
    ozka --plugins jira,jenkins
    › do SHOP-7

| Step | Ozka | Asks you |
|---|---|---|
| 1. Read | Gets the ticket and lists its requirements | only if one is unclear |
| 2. Edit | Changes the code | each edit, unless `--auto` |
| 3. Check | Runs linters and tests in the sandbox | each command, unless `--auto` |
| 4. Push | `publish_branch` to a new branch | always |
| 5. Build | Starts or finds the Jenkins build and waits | to start one: always |
| 6. Fix | On red, reads the log, fixes the cause, goes back to 3. At most 3 rounds | as above |
| 7. Report | Lists each requirement with its proof | |

You review and merge. Ozka never does. The rules are in the
[`ticket-to-green`](../ozka/skills/on-demand/ticket-to-green/SKILL.md) skill, and work in any project.

## A real run

[This log](../logs/20261230-ticket/SHOP-7.txt) is one live run on the free model, with stand-in Jira and
Jenkins servers and every approval answered "yes". The ticket's obvious fix broke an empty-cart rule that only the
end-to-end tests knew. Build 1 failed, Ozka read the log, fixed the cause, added a test, and build 2
passed. It took 10 minutes, mostly waiting for the free API. One run is not a benchmark.

## End-to-end tests

They run in Jenkins, not on your Mac, because Ozka's shell has no network. Your pipeline needs a stage
that starts the app and tests it. For example:

```groovy
pipeline {
  agent any
  parameters { string(name: 'BRANCH', defaultValue: 'dev') }
  stages {
    stage('Unit') { steps { sh 'make test' } }
    stage('End to end') {
      steps {
        sh 'docker compose up -d --wait'
        sh 'make e2e'
      }
      post { always { sh 'docker compose down -v' } }
    }
  }
  post { always { junit 'reports/*.xml' } }
}
```

`junit` matters: with it, Ozka reads the failed tests directly instead of searching the log.

## Tell Ozka about your project

Ozka reads `AGENTS.md` in the folder you open. Add:

```markdown
## Tickets and CI
- Tickets: Jira project SHOP
- Jenkins job: shop/backend (parameter BRANCH)
- Checks before a push: `make lint test`
```
