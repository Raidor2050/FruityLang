# Other people's work in FruityLang

The live ears of the Create tab use:

- **sherpa-onnx** 2.0.4, by the k2-fsa project (https://github.com/k2-fsa/sherpa-onnx). Apache License 2.0.
- **ONNX Runtime**, which comes with it. Copyright (c) Microsoft Corporation. MIT License (text below).
- **sherpa-onnx-streaming-zipformer-en-20M-2023-02-17**, the speech model, by the same project. Apache License 2.0.
  It is not inside FruityLang: it is fetched once, when asked for in Settings, from FruityLang's own release page, unchanged except for the
  files' names. It was trained on LibriSpeech (V. Panayotov, G. Chen, D. Povey, S. Khudanpur, 2015), CC BY 4.0,
  https://www.openslr.org/12

The Apache License 2.0 is at https://www.apache.org/licenses/LICENSE-2.0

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
