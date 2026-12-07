# 第三方组件与版权声明 / Third-Party Notices

**精琢 V1.0**（Jingzhuo V1.0）原创代码适用 [`LICENSE`](LICENSE)（**PolyForm Noncommercial License 1.0.0**，仅限非商业个人学习与研究）；原创文档、规则结论、校准参数与图表适用 [`LICENSE-CONTENT.md`](LICENSE-CONTENT.md)（**CC BY-NC 4.0**）。侵权边界与免责声明见 [`NOTICE.md`](NOTICE.md)。

**重要区分**：下列第三方组件各自按其**原始许可**授权（MIT/BSD 等，允许商用的是这些组件本身，而非本包）；「精琢 V1.0」**整体组合包**（含原创代码、规则、参数、图表与封装）仅按本包的**非商业许可**分发。本包为 source-available，不是 OSI 认证开源。

## 1. iztro（MIT License）

- **位置**：`static/vendor/iztro.min.js`（v2.6.5 本地离线核心包）
- **项目地址**：<https://github.com/SylarLong/iztro>
- **用途**：前端紫微斗数星盘基础排盘计算。
- **原文许可与版权行**（随包保留）：

```text
MIT License

Copyright (c) 2023 All Contributors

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
```

## 2. lunar-python（MIT License）

- **依赖项**：`requirements.txt`（`lunar-python>=1.4.0`）
- **项目地址**：<https://github.com/6tail/lunar-python>
- **用途**：公历/农历转换、节气交节与基础干支历法计算。
- **原文许可与版权行**：

```text
MIT License

Copyright (c) 2020 6tail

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
```

## 3. Flask（BSD-3-Clause License）

- **依赖项**：`requirements.txt`（`flask>=3.0.0`）
- **项目地址**：<https://github.com/pallets/flask>
- **用途**：本地 Web 服务与 API 路由。
- **原文许可与版权行**：

```text
Copyright 2010 Pallets

Redistribution and use in source and binary forms, with or without
modification, are permitted provided that the following conditions are
met:

1. Redistributions of source code must retain the above copyright
   notice, this list of conditions and the following disclaimer.

2. Redistributions in binary form must reproduce the above copyright
   notice, this list of conditions and the following disclaimer in the
   documentation and/or other materials provided with the distribution.

3. Neither the name of the copyright holder nor the names of its
   contributors may be used to endorse or promote products derived from
   this software without specific prior written permission.

THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS
"AS IS" AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT
LIMITED TO, THE IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A
PARTICULAR PURPOSE ARE DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT
HOLDER OR CONTRIBUTORS BE LIABLE FOR ANY DIRECT, INDIRECT, INCIDENTAL,
SPECIAL, EXEMPLARY, OR CONSEQUENTIAL DAMAGES (INCLUDING, BUT NOT LIMITED
TO, PROCUREMENT OF SUBSTITUTE GOODS OR SERVICES; LOSS OF USE, DATA, OR
PROFITS; OR BUSINESS INTERRUPTION) HOWEVER CAUSED AND ON ANY THEORY OF
LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY, OR TORT (INCLUDING
NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE OF THIS
SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.
```

## 4. 公开基准赛事致谢与版权声明

- 本项目公开基准评测引用 HKJFMA 主办之历届**全球算命师大赛**（2018–2021、2023–2024）公开赛况与官方答案。
- 赛事原题与官方答案表之著作权完全归属主办方及各位出题老师，本仓库**绝不二次分发任何赛事原题全文、答案原图或第三方版权书籍**；`benchmarks/` 仅含本引擎自己的封存预测 JSON、SHA-256、聚合指标与评分脚本（详见 [`NOTICE.md`](NOTICE.md)）。