# 投标书 OOXML 实操配方

适用于直接编辑解包后的 `word/document.xml` / `word/styles.xml`。所有片段均需按当前模板实际样式调整，禁止把某份文档的 `styleId` 硬编码套用到新模板。

## 1. 先核对样式与大纲级别，不改模板样式

在 `word/styles.xml` 中按 `w:name` 查样式 ID 与 `w:outlineLvl`：

```python
import xml.etree.ElementTree as ET
W = '{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'
root = ET.parse('word/styles.xml').getroot()
for st in root.findall(f'{W}style'):
    sid = st.get(f'{W}styleId')
    name = st.find(f'{W}name')
    ol = st.find(f'.//{W}outlineLvl')
    if name is not None and ('heading' in name.get(f'{W}val', '').lower()
                             or '标题' in name.get(f'{W}val', '')
                             or 'toc' in name.get(f'{W}val', '').lower()):
        print(sid, name.get(f'{W}val'), ol.get(f'{W}val') if ol is not None else '-')
```

- 一级章节（`一、`、`二、`…）必须共用同一个 `heading 1`（`outlineLvl=0`），不能因位于“实施方案”之后被降为 `heading 2/3`。
- 目录缩进由 `toc 1/2/3/4` 样式控制；正文段落优先复用模板原段落的 `open_tag` 与 `pPr`。

## 2. 截图与图注三段绑定（防跨页拆分、图注在图下居中）

将 `图 4-1 标题。功能说明……` 这类混排段落拆成三段：

1. **功能说明段**：保留原段落属性，加 `<w:keepNext/>`：
   ```xml
   <w:p><w:pPr><w:keepNext/><w:spacing w:before="40" w:after="40"/></w:pPr>
     <w:r><w:t xml:space="preserve">功能说明文字……</w:t></w:r></w:p>
   ```
2. **截图段**：居中、单倍行距、与图注绑定；图片 `cx`/`cy` 同步乘缩放系数（如 `0.93`）：
   ```xml
   <w:p><w:pPr><w:keepNext/><w:spacing w:before="0" w:after="0" w:line="240" w:lineRule="auto"/>
     <w:jc w:val="center"/></w:pPr>
     <w:r><w:drawing>…（wp:extent 与 a:ext 的 cx/cy 需同步缩放）…</w:drawing></w:r></w:p>
   ```
   注意：`wp:extent` 与 `a:xfrm/a:ext` 两处 `cx`/`cy` 都要改。
3. **图注段**：宋体五号（`sz=21` 半磅）、居中：
   ```xml
   <w:p><w:pPr><w:spacing w:before="40" w:after="100" w:line="240" w:lineRule="auto"/>
     <w:jc w:val="center"/>
     <w:rPr><w:rFonts w:ascii="宋体" w:hAnsi="宋体" w:eastAsia="宋体"/>
       <w:sz w:val="21"/><w:szCs w:val="21"/></w:rPr></w:pPr>
     <w:r><w:rPr><w:rFonts w:ascii="宋体" w:hAnsi="宋体" w:eastAsia="宋体"/>
       <w:sz w:val="21"/><w:szCs w:val="21"/></w:rPr>
       <w:t xml:space="preserve">图 4-1 标题</w:t></w:r></w:p>
   ```

A4 纵向（可用高约 `717 pt`）下，PC 横屏截图缩至约 `422×277 pt` 时，一页可稳定排 2 组“说明+截图+图注”。

## 3. 消除空白页与半空页

- **孤立分隔页**：若 `附：同类项目业绩证明材料` 与紧随其后的 `业绩1：…` 都带 `<w:pageBreakBefore/>`，前者会独占一页。删掉第二个标题的 `<w:pageBreakBefore/>`，让“附：标题 + 业绩1标题 + 首张扫描件”同页呈现。
- **表格后落款溢出**：填完业绩表/报价表后若落款被挤到下一页，检查表格后是否有多余空段落（尤其带分页符或固定行距的空 `<w:p>`），删除多余空段落，不要缩小模板字号。
- **末尾空白页**：文档末尾分节符/空段落溢出产生空白页时，检查最后一个 `<w:sectPr>` 前的空段落。
- **手机截图一页一张大片空白**：缩小截图显示高度，并在上方补充该页面的功能说明、交互逻辑与业务价值，使页面内容饱满。

## 4. 多处编辑必须倒序应用并校验 XML

```python
import re, xml.etree.ElementTree as ET
# 注意排除自闭合空段落 <w:p .../>，否则非贪婪匹配会吞掉下一个段落的开始标签
paras = [(m.start(), m.end(), m.group(0))
         for m in re.finditer(r'<w:p(?:\s[^>]*[^/])?>.*?</w:p>|<w:p(?:\s[^>]*)?/>', doc, re.S)]
edits = {}  # (start, end) -> new_xml
# …收集 edits…
for (s, e), np in sorted(edits.items(), key=lambda kv: kv[0][0], reverse=True):
    doc = doc[:s] + np + doc[e:]
ET.fromstring(doc)  # 写回前必须良构性校验
```

## 5. 适配 WPS 重新保存

用户在 WPS 中编辑并保存后：
- 未引用媒体会被清理，媒体文件名会重排，高分辨率 PNG 可能被降采样（如 `3465×2273` 降为 `1386×909`）。
- 段落的 `w14:paraId` 可能变化或重新生成。
- 因此：**每轮必须重新 snapshot**；定位段落用“归一化文本 + 章节范围 + 结构特征”，不要跨轮硬编码 `paraId`、段落索引或 `media/imageN.png` 文件名。
