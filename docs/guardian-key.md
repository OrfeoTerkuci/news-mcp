# Guardian API key

The Guardian tools need a free developer key. The Belgian sources work without one. For the short
version, see [Guardian API key](../README.md#guardian-api-key) in the README.

## Without a key

The server still runs, with the four Belgian sources:
- `list_sources` shows the Guardian as unavailable and says why.
- `search_news` and `get_article` return an error that explains how to set the key.
- The server logs one warning at startup.

## Storing the key

1. Register at <https://open-platform.theguardian.com/access/> and choose **Developer**.
2. Store the key:

   ```powershell
   uvx --from git+https://github.com/orfeoterkuci/news-mcp news-mcp setup
   ```

   This asks for the key with hidden input, tests it with one Guardian call, and saves it only if
   that works. The key goes into the credential store of your operating system: Windows Credential
   Manager, macOS Keychain or the Linux Secret Service.
3. Restart your MCP client.

`setup --show` says whether a key is set and where it comes from, without showing it.
`setup --reset` removes the stored key.

## What the credential store protects against

The credential store keeps the key out of plain text config files. It doesn't hide the key from
other programs: anything that runs under your user account can still read it.

## Using an environment variable instead

Set `GUARDIAN_API_KEY` in the MCP server's environment, for example on a machine without
a credential store. If both are set, the stored key is used and the variable is ignored. After `setup --reset`, the variable applies again.

[Using it from an MCP client](../README.md#using-it-from-an-mcp-client) shows where the variable
goes in Claude Desktop and Claude Code.

## Limits and terms

A developer key allows up to 1 call per second and 500 calls per day, and is for non-commercial
use only. The Guardian lists some AI uses under its commercial terms, so check
[its terms](https://www.theguardian.com/open-platform/terms-and-conditions) for your use.
