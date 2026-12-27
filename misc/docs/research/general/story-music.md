# Music for spoken stories (research, 2026-12-27)

What a story's music is for, how much of it, how to make it sound like a place and time, and how to order it cheaply. The practice is in the `arioso-story-music` skill; this note holds the sources. **[read]**: the source was read. **[search]**: only a search summary was, so check it before relying on it.

## Findings

- **Functions.** Writing on radio drama separates signature, curtain, bridge and background music. A bridge seldom passes ten seconds, comments on the scene that ended and foreshadows the next [1] [search].
- **Placement.** Tony Palermo treats sound effects as action and music as reaction. The usual transition is dialogue, a moment of silence, then music for the next scene. For scenes of opposite moods: score only one, or write one cue that turns. Music before a scare warns the listener; after it, it lengthens the reaction. Reserve instruments for roles; a returning tune ties distant scenes together; test cues at low volume, where the bass disappears; sometimes silence is the most appropriate music [2] [read].
- **Restraint.** NPR's training guide warns against stock cues and against manipulating listeners, and says music cannot repair weak material [3] [search].
- **Level.** Published advice for music under speech lies between about 10 and 20 dB; one broadcast paper gives 10 LU for music under commentary and at least 15 LU for ambience [4] [search]. No child-specific figure was found: more distance is a cautious choice, not a measured one.
- **Children.** One study of 86 children aged 6 to 8 reported better vocabulary and retelling with background music while hearing a story; the wider evidence is mixed [search; no stable link found].
- **Adventure colour.** The Lydian mode's raised fourth is a common film device for wonder and departure [5] [search].
- **Example of period research: England in the 1660s.** The broken consort mixes viol or violin, flute or recorder, lute, cittern, bandora and bass viol [6] [search]. Pepys's diary mentions recorder, flageolet, lyra viol, violin and lute, and Charles II set up a band of 24 violins on the French model [7] [read].

## Ordering music by the second

- ElevenLabs lists its Music API at $0.15 a minute, billed by duration [8] [read]. Measured: a six-cue, 82 s order returned 82.03 s and was charged 2,174 credits (26.5 a second). One measurement: it does not show how very short orders are rounded.
- A plan for `music_v2` and `music_v2_5` holds up to 30 chunks of 3 to 120 s, each with its own wanted and unwanted styles and a setting for how closely it follows its neighbours. The first chunk's styles weigh most [9] [read].
- Measured in the same order: five cues came out usable; the last, ordered as a slower return of the first cue's tune, came out as a held chord.
- Naming a tune book of 1651 in the styles was refused with `copyrighted_material_detected`; the same plan describing the style passed. No charge was seen for the refusals.

## References

1. [University of Salford repository, on radio drama music, citing Kremenliev (1949)](https://salford-repository.worktribe.com/OutputFile/2126351)
2. [Tony Palermo, on scoring radio drama](https://ruyasonic.com/mus_score_1.htm)
3. [NPR Training, Score! Best practices for using music in audio storytelling](https://www.npr.org/sections/npr-training/2025/05/31/g-s1-67187/score-best-practices-for-using-music-in-audio-storytelling)
4. [University of Salford repository, on speech and background levels in broadcast](https://salford-repository.worktribe.com/OutputFile/1489990)
5. [MusicRadar, A quick guide to the music theory of cinematic music](https://www.musicradar.com/how-to/a-quick-guide-to-the-music-theory-of-cinematic-music)
6. [Wikipedia, Broken consort](https://en.wikipedia.org/wiki/Broken_consort)
7. [Interlude, 17th-century music making in the world of Samuel Pepys](https://interlude.hk/17th-century-music-making-in-the-world-of-samuel-pepys/)
8. [ElevenLabs API pricing](https://elevenlabs.io/pricing/api)
9. [ElevenLabs, Composition plans](https://elevenlabs.io/docs/eleven-api/guides/how-to/music/composition-plans)
