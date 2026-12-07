# Give agents contributor-issued access tokens

Contributors issue revocable API tokens in private profile settings. Tokens default to 30 days and the contributor can choose an expiry date. This supersedes the session-bound lifetime in [ADR 0003](./0003-scoped-agent-grants.md) so an agent can work between sign-ins.

Assign each token to one contributor-owned bot account. Record the contributor and the specific bot that performed a write. Both are needed to distinguish an agent-authored Practice from a human-authored Practice later edited by an agent.

A read-write-admin token can issue further tokens. Each delegated token expires by its issuer’s deadline, and revoking the issuer revokes its descendants. This preserves the owner’s chosen access window across delegation. Changes to linked logins and the primary account require the human owner to use OAuth.
