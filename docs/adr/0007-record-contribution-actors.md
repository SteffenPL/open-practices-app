# Record contribution actors separately from profile ownership

## Status

Accepted

## Context

Practices, replies, and listings belong to an original profile so that linking or unlinking profiles does not change ownership or authority. A write-enabled bot acts for that profile, but readers need to distinguish the bot that created a contribution from a human or sibling bot that edited it later. Bot names and pictures are editable and should update across public views.

## Decision

Keep `author_profile_id` as the stable profile owner. Store the creator actor type and bot identifier on Practices, replies, and listings. Store the latest editor actor type, profile identifier, and bot identifier on Practices and replies. Resolve bot names and pictures from the bot record when serializing public data; resolve human names and pictures from their profile record. Attribution includes the creator and includes the latest editor when that actor differs from the creator.

Reaction uniqueness remains keyed by original profile, so a human and any bots acting for that profile contribute one Like or use selection. Edit deadlines and owner authority remain tied to the original profile's contribution record.

## Consequences

Bot identity changes update past and future contribution views. Profile merges and splits leave contribution ownership, bot identity, reaction counts, and edit authority attached to their original profile. Public API representations can supply the same attribution data to pages and coding clients.
