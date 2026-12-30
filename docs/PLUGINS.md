# Plugins

A plugin is one JSON file that connects Ozka to MCP servers.

    ozka --list-plugins
    ozka --plugins docs,github

To load some every time, set `OZKA_PLUGINS=docs` in `.env`.

| Plugin | Gives Ozka | Put in `.env` |
|---|---|---|
| `docs` | Current library docs (Context7) and answers about public repositories (DeepWiki) | nothing |
| `github` | Issues, pull requests and Actions runs, read-only | `GITHUB_TOKEN` |
| `jira` | Read and search tickets; comment and change status after you approve | `JIRA_EMAIL`, `JIRA_API_TOKEN` |
| `jenkins` | Builds, logs and test results; start a build after you approve | `JENKINS_URL`, `JENKINS_USER`, `JENKINS_API_TOKEN` |

`docs` was tested against the live servers. `jira`, `jenkins` and `github` follow their makers' documentation
and were tested only with stand-ins or without a sign-in, because they need your account.

### Jira
Uses [Atlassian's own server](https://github.com/atlassian/atlassian-mcp-server), for Jira Cloud.
1. An organization admin must allow API-token sign-in for the Atlassian MCP server.
2. [Create an API token](https://developer.atlassian.com/cloud/rovo-mcp/guides/configuring-authentication-via-api-token/)
   with the scopes `read:jira:agent-interface`, `search:jira:agent-interface` and, to comment or change
   status, `write:jira:agent-interface`.

### Jenkins
Uses the [Jenkins project's own plugin](https://plugins.jenkins.io/mcp-server/).
1. An admin installs **MCP Server** in Jenkins.
2. Create a token under your user → Security → Add new token.
3. Set `JENKINS_URL` without a slash at the end.

## Add your own

Save `~/.ozka/plugins/<name>.json`. It uses the same `mcpServers` format as other MCP clients:

```json
{
  "description": "Shown by --list-plugins",
  "mcpServers": {
    "tracker": {
      "type": "http",
      "url": "https://mcp.example.com/mcp",
      "headers": { "Authorization": "Bearer ${TRACKER_TOKEN}" }
    }
  },
  "tools": ["get_item", "add_comment"],
  "autoApprove": ["get_item"]
}
```

| Key | Meaning |
|---|---|
| `mcpServers` | Required. `url` for a remote server, or `command`, `args` and `env` for a local program |
| `basicAuth` | Two variable names, user and token, sent as HTTP Basic sign-in |
| `tools` | Only these tools reach the model. Leave it out to allow all |
| `autoApprove` | These run without asking. List only tools that cannot change anything |

`${NAME}` is read from `.env`. Never write a token in the file. A file in `~/.ozka/plugins` replaces a
built-in plugin with the same name.

**A local server runs outside the sandbox, with your permissions.** Add only programs you trust.
