# Cite Skills and Bundles by artifact permalink

Accepted for the Skill and Bundle redesign in [spec #41](https://github.com/SteffenPL/open-practices-app/issues/41).

A repository URL identifies an external source. Several people can list that source, and a text-authored artifact may have no external source at all. Give each Skill or Bundle its own permanent address at `/artifacts/<uuid>`. The readable collection address uses a verified GitHub login or profile UUID and a title-derived slug. A profile merge, GitHub rename or artifact rename can change the readable address.

Store the permanent destination when someone picks an artifact mention or pastes its short URL. Render its current short label unless the author wrote a custom label. Record an explicit subject only when someone publishes through **Write a Practice about this**. List those Practices on the artifact. URL search continues to find ordinary references under [ADR 0004](0004-identify-tools-by-url.md).

The permalink survives deletion as a removed notice. A new artifact can reuse a short address while earlier citations still identify their original subject. Resolving the label at read time keeps published prose and its edit history intact.
