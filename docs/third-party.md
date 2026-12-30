# Other people's work in FruityLang

The live ears of the Create tab use:

- **sherpa-onnx** 2.0.4, by the k2-fsa project (https://github.com/k2-fsa/sherpa-onnx). Apache License 2.0.
- **ONNX Runtime**, which comes with it. Copyright (c) Microsoft Corporation. MIT License (text below).
- **sherpa-onnx-streaming-zipformer-en-20M-2023-02-17**, the speech model, by the same project. Apache License 2.0.
  It is not inside FruityLang: it is fetched once, when asked for in Settings, from FruityLang's own release page, unchanged except for the
  files' names. It was trained on LibriSpeech (V. Panayotov, G. Chen, D. Povey, S. Khudanpur, 2015), CC BY 4.0,
  https://www.openslr.org/12
- **parakeet-tdt_ctc-110m**, the speech model that listens a second time, by NVIDIA (https://huggingface.co/nvidia/parakeet-tdt_ctc-110m).
  Creative Commons Attribution 4.0, https://creativecommons.org/licenses/by/4.0/legalcode . Changed: converted to ONNX and made smaller (int8)
  by the k2-fsa project. Fetched the same way; NVIDIA doesn't endorse FruityLang.

The Apache License 2.0 is at https://www.apache.org/licenses/LICENSE-2.0

Splitting a song into stems uses:

- **HT-Demucs**, the model, by Alexandre Defossez and others at Meta (https://github.com/facebookresearch/demucs). MIT
  License. Converted to ONNX by StemSplitio (https://huggingface.co/StemSplitio/htdemucs-onnx), MIT License.
  It is not inside FruityLang: it is fetched once from Hugging Face, when you ask for stems, and checked before use.
  It runs in the ONNX Runtime above.

The studio ear, which finds the notes in a recording, uses:

- **Dettato** 2.0.1, Copyright 2026 KobiMusic (https://github.com/kobimusic/dettato): its transcriber and its drum-kit
  model. Apache License 2.0. This product includes software and model weights developed by KobiMusic. Changed: turned into
  ONNX files, with the transcriber's weights stored in half precision, and its input and output code written again in Python
  with NumPy. It is not inside FruityLang: it is fetched once, when asked for, from FruityLang's own release page, with its
  licence. It runs in the ONNX Runtime above.

MIDI files are looked up on **BitMidi** (https://bitmidi.com) when you press Look up MIDI, one file at a time. They are
made by fans; the songs belong to their writers. FruityLang includes none of them.

## The MIT License (ONNX Runtime)

Permission is hereby granted, free of charge, to any person obtaining a copy of this software and associated
documentation files (the "Software"), to deal in the Software without restriction, including without limitation the
rights to use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of the Software, and to
permit persons to whom the Software is furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all copies or substantial portions of the
Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE
WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR
COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR
OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.
