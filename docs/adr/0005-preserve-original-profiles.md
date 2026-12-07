# Preserve original profiles across account merges

Linking accounts combines Practices, Skills, and Bundles in one public profile view. Keep the original profile on each contribution so unlinking can restore separate views with their authorship intact. Changing the primary account supplies new identity defaults and preserves the contributor’s chosen display name and picture.

New human contributions belong to the profile that was primary when they were created. Combine duplicate uses and listings for display while retaining their separate records for unlinking.

For the artifact redesign, each distinct Skill or Bundle retains its own permalink in merged collections, including entries sharing a GitHub source. See [ADR 0008](0008-artifact-permalinks.md).

A bot retains its original owner through a merge or split. Its existing tokens and new posts follow that owner. A bot’s permissions, exports, and any bots it creates stay within its original profile. Bots created by the person from the merged dashboard belong to the current primary profile.
