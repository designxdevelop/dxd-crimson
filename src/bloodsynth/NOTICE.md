# Bloodsynth music and sound effects

Crimson synthesizes its built-in effects with an adapted subset of
[Bloodsynth](https://github.com/LordEmonad/bloodsynth/tree/dee673e5ee1f8ddbce69034b3a476ea050fd155a) by The Emonad Foundation.
The original 16 presets draw on 17 procedural gestures and eight additional voices at 48 kHz.
The source revision is pinned to dee673e5ee1f8ddbce69034b3a476ea050fd155a.

Crimson adds 32 original sounds in `transitions.blood`, `signals.blood`,
`everyday.blood`, `ambience.blood` and `drums.blood`. These use Bloodsynth's
cue renderer, gesture helpers, noise and resonators. They use no added recordings.

Crimson's `instruments.blood` adds 12 original pitched voices using the
Bloodsynth gesture helpers. Crimson's sequencer plays those voices or the
eight percussion effects as a drum kit. The notes, chord voicings, starter
patterns and sequencer are part of Crimson.

Crimson limits the original cue API to its local effects, isolates the source under
the Crimson namespace, and uses the Blood toolchain’s audio and audio.sfx packages.
The cinema helpers for stereo positioning, tuning and friction come from
[Bloodshot](https://github.com/anomalyco/bloodshot) via
[Bloodsynth’s cinema package](https://github.com/LordEmonad/bloodsynth/blob/dee673e5ee1f8ddbce69034b3a476ea050fd155a/pkg/cinema/foley.blood).
[Blood](https://github.com/anomalyco/blood) and Bloodshot are by Anomaly.
Crimson includes no Bloodsynth studio, instrument plugins or playable Field recordings.

## Model credits

The wood knock uses the spectral states and statistics for family 3 from
[Learn22](https://github.com/LordEmonad/bloodsynth/blob/dee673e5ee1f8ddbce69034b3a476ea050fd155a/docs/Learn22.md). The relay and coin edge use the fitted amplitude
envelopes for families 1, 2 and 4 from [Bands24](https://github.com/LordEmonad/bloodsynth/blob/dee673e5ee1f8ddbce69034b3a476ea050fd155a/docs/Bands24.md).
Bloodsynth selected and processed excerpts, measured their spectra and timing,
and fitted the numeric tables. Crimson extracts the four tables and synthesizes
fresh waveforms with seeded excitation.

The underlying collection selections and annotations are credited under
[Creative Commons Attribution 4.0 International](https://creativecommons.org/licenses/by/4.0/)
([license and disclaimer](https://creativecommons.org/licenses/by/4.0/legalcode)).
No endorsement is implied.

- [FoleySet](https://doi.org/10.5281/zenodo.20735877) by Sunshiyu Wang and Alexander Lerch (2026).
  [Upstream credits and preparation](https://github.com/LordEmonad/bloodsynth/blob/dee673e5ee1f8ddbce69034b3a476ea050fd155a/docs/licenses/field/Record.md).
- [FSD50K](https://doi.org/10.5281/zenodo.4060432) by Eduardo Fonseca, Xavier Favory,
  Jordi Pons, Frederic Font and Xavier Serra. Additional curation by Mercedes Collado,
  Ceren Can, Rachit Gupta, Javier Arredondo, Gary Avendano and Sara Fernandez.
  [Upstream credits and preparation](https://github.com/LordEmonad/bloodsynth/blob/dee673e5ee1f8ddbce69034b3a476ea050fd155a/docs/licenses/field/Archive.md).

Bloodsynth identifies the Freesound training inputs below as
[CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/).
For FoleySet that designation relies on the collection authors’ screening.
Individual licenses were not independently reverified, and the designation
covers only rights held by the dedicator.

- Wood knock, FoleySet. Ligidium [193826](https://freesound.org/s/193826/),
  [193829](https://freesound.org/s/193829/), [193841](https://freesound.org/s/193841/),
  [193845](https://freesound.org/s/193845/).
- Wood knock, FSD50K. Adam_N [148945](https://freesound.org/s/148945/),
  [148946](https://freesound.org/s/148946/), [144947](https://freesound.org/s/144947/),
  [144949](https://freesound.org/s/144949/).
- Coin edge, FSD50K. kbnevel [119831](https://freesound.org/s/119831/) and
  skynproduction [91482](https://freesound.org/s/91482/).
- Relay. ProductionNow [195994](https://freesound.org/s/195994/).

The [wood-knock trainer](https://github.com/LordEmonad/bloodsynth/blob/dee673e5ee1f8ddbce69034b3a476ea050fd155a/tools/learn22_train.blood) and
[contact trainer](https://github.com/LordEmonad/bloodsynth/blob/dee673e5ee1f8ddbce69034b3a476ea050fd155a/tools/bands24_train.blood) distinguish these from the
held-out comparisons by 110110010 ([66397](https://freesound.org/s/66397/)),
ekfink ([235481](https://freesound.org/s/235481/)) and greatsoundstube
([629304](https://freesound.org/s/629304/)).

## Bloodsynth

MIT License

Copyright (c) 2026 The Emonad Foundation

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.

## Blood and Bloodshot

MIT License

Copyright (c) 2026 Anomaly

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
