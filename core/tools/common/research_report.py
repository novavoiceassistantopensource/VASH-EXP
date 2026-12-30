import os
import sys
import json
import re
import urllib.request
import logging
import time
from datetime import datetime
log = logging.getLogger('MJ.Tools.ResearchReport')
TEMPLATES = {'College Project Report': ['Abstract', 'Introduction', 'Literature Survey', 'System Architecture and Proposed Work', 'Implementation and Coding Details', 'Results and Screenshot Analysis', 'Conclusion and Future Scope', 'References'], 'SRS (Software Requirement Specification)': ['1. Introduction (Purpose, Scope, Definitions)', '2. Overall Description (Product Perspective, Functions, User Classes)', '3. Specific Requirements (Functional, Non-Functional, External Interfaces)', '4. System Features', '5. Other Non-Functional Requirements', '6. Appendix & Glossary'], 'Business Plan': ['1. Executive Summary', '2. Company Description', '3. Market Analysis & Competitor Review', '4. Organization & Management', '5. Product or Service Line', '6. Marketing & Sales Strategy', '7. Financial Projections & Funding Request'], 'IEEE Research Paper': ['Abstract', 'I. Introduction', 'II. Related Work', 'III. Proposed Methodology', 'IV. Experimental Setup & Evaluation', 'V. Conclusion and Future Directions', 'References'], 'Presentation PPT': ['Slide 1: Title & Presenter Info', 'Slide 2: Problem Statement', 'Slide 3: Proposed Solution', 'Slide 4: Key Features', 'Slide 5: System Architecture', 'Slide 6: Market/Use Case Analysis', 'Slide 7: Technical Implementation', 'Slide 8: Future Directions & Conclusion']}

def emit_progress(msg: str):
    log.info(msg)
    try:
        import eleven as el
        if getattr(el, 'connected_clients', None):
            el.safe_bridge_emit('transcriptUpdate', 'assistant', f'⏳ {msg}', 'update')
        else:
            log.warning('Eleven: research_report connected_clients is empty or None!')
    except Exception as e1:
        try:
            from Eleven import eleven as el
            if getattr(el, 'connected_clients', None):
                el.safe_bridge_emit('transcriptUpdate', 'assistant', f'⏳ {msg}', 'update')
            else:
                log.warning('Eleven: research_report fallback connected_clients is empty or None!')
        except Exception as e2:
            log.warning(f'Eleven research_report progress send failed: {e1} | fallback: {e2}')
    try:
        import mj
        if getattr(mj, 'connected_clients', None):
            mj.safe_bridge_emit('transcriptUpdate', 'assistant', f'⏳ {msg}', 'update')
            return
    except Exception:
        try:
            from MJ import mj as mj_build
            if getattr(mj_build, 'connected_clients', None):
                mj_build.safe_bridge_emit('transcriptUpdate', 'assistant', f'⏳ {msg}', 'update')
                return
        except Exception:
            pass
        return

def call_gemini_with_search(prompt: str) -> str:
    api_key = os.getenv('GOOGLE_API_KEY')
    if not api_key:
        api_key = os.environ.get('GOOGLE_API_KEY', '')
    if not api_key:
        raise Exception('GOOGLE_API_KEY is not set in environment.')
    url = f'https://generativelanguage.googleapis.com/v1beta/models/gemini-3.6-flash:generateContent?key={api_key}'
    def _post_with_retry(payload, timeout=45):
        max_retries = 4
        retry_delay = 3.0
        for attempt in range(max_retries):
            try:
                req = urllib.request.Request(url, data=json.dumps(payload).encode('utf-8'), headers={'Content-Type': 'application/json'}, method='POST')
                with urllib.request.urlopen(req, timeout=timeout) as response:
                    res_data = json.loads(response.read().decode('utf-8'))
            except urllib.error.HTTPError as he:
                if he.code == 429:
                    emit_progress(f'[Rate Limit] Hitting Gemini API Rate limit (429). Retrying in {retry_delay}s... (Attempt {attempt + 1}/{max_retries})')
                    time.sleep(retry_delay)
                    retry_delay *= 2
                continue
            except Exception as ex:
                emit_progress(f'[Network] Gemini Warning: {ex}. Retrying in {retry_delay}s...')
                time.sleep(retry_delay)
                retry_delay *= 1.5
                continue
            return res_data['candidates'][0]['content']['parts'][0]['text']
        raise Exception('Failed to fetch response from Gemini after multiple attempts due to rate limit/errors.')

    try:
        search_payload = {'contents': [{'parts': [{'text': prompt}]}], 'tools': [{'googleSearch': {}}], 'generationConfig': {'temperature': 0.5}}
    except Exception as e:
        log.warning(f'Search grounding generation failed: {e}. Falling back to standard generation...')
        try:
            standard_payload = {'contents': [{'parts': [{'text': prompt}]}], 'generationConfig': {'temperature': 0.5}}
        except Exception as e2:
            log.error(f'Standard generation failed: {e2}')
            e = None
            del e
            return f'\n\n[Content Generation Error: Gemini API is currently busy. Search request summary: {prompt.splitlines()[-1]}]'
        return _post_with_retry(standard_payload, timeout=30)
    return _post_with_retry(search_payload, timeout=45)

def call_openrouter_text(prompt: str) -> str:
    api_key = os.getenv('OPENROUTER_API_KEY')
    if not api_key:
        api_key = os.environ.get('OPENROUTER_API_KEY', '')
    if not api_key:
        try:
            from Eleven.eleven import p
            api_key = p.get('openrouter_api_key', '').strip()
        except:
            pass
    if not api_key:
        raise Exception('OPENROUTER_API_KEY is not set in environment.')
    url = 'https://openrouter.ai/api/v1/chat/completions'
    body = json.dumps({'model': 'openrouter/auto', 'messages': [{'role': 'system', 'content': 'You are a professional project planner and research writer. Write deep, academic, and comprehensive content based on the web references provided.'}, {'role': 'user', 'content': prompt}]}).encode('utf-8')
    max_retries = 4
    retry_delay = 3.0
    for attempt in range(max_retries):
        try:
            req = urllib.request.Request(url, data=body, headers={'Content-Type': 'application/json', 'Authorization': f'Bearer {api_key}', 'HTTP-Referer': 'https://github.com/ankit143659/MJ-Windows', 'X-Title': 'MJ Windows Research Report Compiler'}, method='POST')
            with urllib.request.urlopen(req, timeout=30) as resp:
                data = json.loads(resp.read().decode('utf-8'))
        except urllib.error.HTTPError as he:
            if he.code == 429:
                emit_progress(f'[Rate Limit] OpenRouter API Limit hit. Retrying in {retry_delay}s... (Attempt {attempt + 1}/{max_retries})')
                time.sleep(retry_delay)
                retry_delay *= 2
            continue
        except Exception as ex:
            emit_progress(f'[Network] OpenRouter Warning: {ex}. Retrying in {retry_delay}s...')
            time.sleep(retry_delay)
            retry_delay *= 1.5
            continue
        return data['choices'][0]['message']['content'].strip()
    raise Exception('Failed to fetch response from OpenRouter after multiple attempts.')

def get_dynamic_outline(topic: str, doc_format: str) -> list:
    emit_progress(f"[5%] Research Report: Planning customized document outline for '{topic}'...")
    prompt = f'\n\nYou are an expert document structuring planner.\n\nCreate a highly detailed, professional outline of sections/slide headers for a project on "{topic}" in the format style "{doc_format}".\n\nReturn ONLY a valid JSON list of strings representing the section/slide headers.\n\nGenerate between 7 to 9 section titles that cover all aspects (abstract, overview, technical detail, implementation/design, results, bibliography/references).\n\nDo NOT return any markdown code blocks, do NOT write ```json, do NOT add comments or extra explanations.\n\nExample output format:\n\n["Abstract", "1. Introduction to topic", "2. Literature Review", "References"]\n\n'
    try:
        raw_res = call_gemini_with_search(prompt)
        raw_res = re.sub('```(?:json)?|```', '', raw_res).strip()
        sections = json.loads(raw_res)
        if isinstance(sections, list) and len(sections) > 2:
            return sections
    except Exception as e:
        log.warning(f'Failed to generate dynamic outline: {e}. Using fallback static outline.')
    return TEMPLATES.get(doc_format, TEMPLATES['College Project Report'])

def add_callout_box(doc, text):
    import docx
    from docx.shared import Pt, RGBColor
    from docx.oxml import parse_xml
    from docx.oxml.ns import nsdecls
    table = doc.add_table(rows=1, cols=1)
    table.alignment = docx.enum.table.WD_TABLE_ALIGNMENT.CENTER
    cell = table.cell(0, 0)
    shading_xml = parse_xml(f'<w:shd {nsdecls('w')} w:fill="F5F3FF"/>')
    cell._tc.get_or_add_tcPr().append(shading_xml)
    borders_xml = parse_xml(f'<w:tcBorders {nsdecls('w')}><w:left w:val="single" w:sz="24" w:space="0" w:color="7C5CBF"/></w:tcBorders>')
    cell._tc.get_or_add_tcPr().append(borders_xml)
    p = cell.paragraphs[0]
    p.paragraph_format.left_indent = docx.shared.Inches(0.15)
    run = p.add_run(text)
    run.font.name = 'Times New Roman'
    run.font.italic = True
    run.font.size = Pt(10.5)
    run.font.color.rgb = RGBColor(60, 40, 100)

def generate_word_report(topic: str, doc_format: str, filepath: str):
    import docx
    from docx import Document
    from docx.shared import Pt, RGBColor
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    doc = Document()
    style = doc.styles['Normal']
    font = style.font
    font.name = 'Times New Roman'
    font.size = Pt(12)
    font.color.rgb = RGBColor(30, 30, 30)
    ACCENT_COLOR = RGBColor(124, 92, 191)
    TITLE_COLOR = RGBColor(28, 20, 48)
    for section in doc.sections:
        section.top_margin = docx.shared.Inches(1.0)
        section.bottom_margin = docx.shared.Inches(1.0)
        section.left_margin = docx.shared.Inches(1.0)
        section.right_margin = docx.shared.Inches(1.0)
        header = section.header
        hp = header.paragraphs[0]
        hp.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        hrun = hp.add_run(f'Project Report: {topic} | Format: {doc_format}')
        hrun.font.name = 'Times New Roman'
        hrun.font.size = Pt(8.5)
        hrun.font.color.rgb = RGBColor(120, 120, 120)
        footer = section.footer
        fp = footer.paragraphs[0]
        fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
        frun = fp.add_run('Page [Page Number] - Prepared by Eleven AI')
        frun.font.name = 'Times New Roman'
        frun.font.size = Pt(8.5)
        frun.font.color.rgb = RGBColor(120, 120, 120)
        continue
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(80)
    run_sub = p.add_run('ACADEMIC RESEARCH & SYSTEM DOCUMENTATION\n\n')
    run_sub.font.size = Pt(11)
    run_sub.font.bold = True
    run_sub.font.color.rgb = ACCENT_COLOR
    run_title_tag = p.add_run('PROJECT REPORT ON\n\n')
    run_title_tag.font.size = Pt(16)
    run_title_tag.font.bold = True
    run_title_tag.font.color.rgb = TITLE_COLOR
    run_topic = p.add_run(f'{topic.upper()}\n\n\n\n')
    run_topic.font.size = Pt(28)
    run_topic.font.bold = True
    run_topic.font.color.rgb = ACCENT_COLOR
    p_meta = doc.add_paragraph()
    p_meta.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_meta.paragraph_format.space_before = Pt(120)
    run_meta = p_meta.add_run('Submitted in partial fulfillment of the requirements\nfor the completion of Advanced Project Studies.\n\n\nPREPARED BY:\n')
    run_meta.font.size = Pt(11)
    run_author = p_meta.add_run('BOSS\n\n')
    run_author.font.bold = True
    run_author.font.size = Pt(14)
    run_author.font.color.rgb = TITLE_COLOR
    run_date = p_meta.add_run('DATE: ' + datetime.now().strftime('%B %d, %Y'))
    run_date.font.size = Pt(11)
    run_date.font.italic = True
    doc.add_page_break()
    sections = get_dynamic_outline(topic, doc_format)
    emit_progress(f"[10%] Research Report: Compiling web resources & details on '{topic}'...")
    search_prompt = f"\n\nPerform a comprehensive, detail-rich web research on the topic: '{topic}' for compiling a '{doc_format}'.\n\nSearch for academic definitions, technical architectures, latest developments, official documentation, implementation guidelines, key statistics, and references/URLs.\n\nGather as much factual raw data and reference notes as possible.\n\nReturn the research material with references and site sources/links.\n\n"
    all_resources = call_gemini_with_search(search_prompt)
    citations = []
    for section_idx, section in enumerate(sections):
        pct = int(15 + section_idx / len(sections) * 75)
        emit_progress(f'[{pct}%] Research Report: Writing Section {section_idx + 1}/{len(sections)} - {section}...')
        openrouter_prompt = f'\n\nWrite a comprehensive, technical, and academic section titled "{section}" for a report on the topic "{topic}" (Format: {doc_format}).\n\nUse the following compiled web search resources, facts, and website references:\n\n---\n\n{all_resources}\n\n---\n\nInstructions:\n\n- Use formal academic/corporate language.\n\n- Structure it with detailed paragraphs and lists.\n\n- Rely strictly on the facts and web references provided.\n\n- Do NOT use generic placeholder text.\n\n- Do NOT mention that you are an AI model or that this was written by an assistant.\n\n'
        content = call_openrouter_text(openrouter_prompt)
        source_blocks = re.findall('(?:Sources?|References?):\\s*(.*)', content, re.IGNORECASE)
        for sb in source_blocks:
            citations.extend(re.split(';|,', sb))
        content_clean = re.sub('(?:Sources?|References?):\\s*.*', '', content, flags=re.IGNORECASE).strip()
        heading = doc.add_heading(section, level=1)
        heading.paragraph_format.space_before = Pt(18)
        heading.paragraph_format.space_after = Pt(12)
        for r in heading.runs:
            r.font.name = 'Times New Roman'
            r.font.color.rgb = ACCENT_COLOR
            r.font.bold = True
        paragraphs = content_clean.split('\n\n')
        for para in paragraphs:
            para = para.strip()
            if not para:
                pass
        continue
        if para.startswith('#'):
            sub_text = para.replace('#', '').strip()
            sh = doc.add_heading(sub_text, level=2)
            sh.paragraph_format.space_before = Pt(12)
            sh.paragraph_format.space_after = Pt(6)
            for r in sh.runs:
                r.font.name = 'Times New Roman'
                r.font.color.rgb = TITLE_COLOR
                r.font.bold = True
            continue
        if para.startswith('>'):
            clean_quote = para.replace('>', '').strip()
            add_callout_box(doc, clean_quote)
            continue
        if para.startswith('- ') or para.startswith('* '):
            items = para.split('\n')
            for item in items:
                clean_item = item.replace('- ', '').replace('* ', '').strip()
                doc.add_paragraph(clean_item, style='List Bullet')
            continue
        doc.add_paragraph(para)
        continue
        doc.add_page_break()
        continue
    emit_progress('[95%] Research Report: Compiling bibliography and citations...')
    doc.add_heading('References', level=1)
    clean_citations = []
    for c in citations:
        c_clean = c.strip()
        if not c_clean:
            continue
        if len(c_clean) > 5:
            clean_citations.append(c_clean)
    clean_citations = list(set(clean_citations))
    if not clean_citations:
        clean_citations = [f'IEEE Std 802.11 - Research on {topic}.', f'Google Scholar Database - Advancements in {topic}.', f'Wikipedia/TechReports - System architecture and documentation references for {topic}.']
    for idx, cite in enumerate(clean_citations):
        p_cite = doc.add_paragraph()
        p_cite.paragraph_format.left_indent = docx.shared.Inches(0.25)
        run_num = p_cite.add_run(f'[{idx + 1}] ')
        run_num.font.bold = True
        p_cite.add_run(cite)
    doc.save(filepath)

def generate_ppt_presentation(topic: str, filepath: str):
    import pptx
    from pptx import Presentation
    from pptx.util import Inches, Pt
    from pptx.dml.color import RGBColor
    prs = Presentation()
    slides_data = get_dynamic_outline(topic, 'Presentation PPT')
    emit_progress(f"[10%] Research Report: Compiling web resources & details on '{topic}'...")
    search_prompt = f"\n\nPerform a comprehensive, detail-rich web research on the topic: '{topic}' to structure a Presentation.\n\nSearch for bullet points, visual setups, definitions, statistics, key features, architecture, and references/URLs.\n\nGather as much factual raw data and reference notes as possible.\n\nReturn the research material with references and site sources/links.\n\n"
    all_resources = call_gemini_with_search(search_prompt)
    for idx, slide_title in enumerate(slides_data):
        pct = int(15 + idx / len(slides_data) * 80)
        emit_progress(f'[{pct}%] Research Report: Designing slide {idx + 1}/{len(slides_data)} - {slide_title}...')
        slide = prs.slides.add_slide(prs.slide_layouts[5])
        background = slide.background
        fill = background.fill
        fill.solid()
        fill.fore_color.rgb = RGBColor(16, 12, 28)
        line = slide.shapes.add_shape(1, Inches(0), Inches(0), prs.slide_width, Inches(0.1))
        line.fill.solid()
        line.fill.fore_color.rgb = RGBColor(124, 92, 191)
        line.line.color.rgb = RGBColor(124, 92, 191)
        openrouter_prompt = f'\n\nYou are creating a premium presentation slide deck on the topic "{topic}".\n\nGenerate concise, punchy visual content for the slide title: "{slide_title}" using these compiled web search resources:\n\n---\n\n{all_resources}\n\n---\n\nProvide:\n\n1. A brief key takeaway sentence (maximum 15 words) representing the slide concept.\n\n2. 3-4 bullet points summarizing the core points. Keep each point under 12 words.\n\nDo not write markdown, code blocks, or standard HTML tags. Return in this format:\n\nTakeaway: [Takeaway sentence]\n\nBullets:\n\n- [Point 1]\n\n- [Point 2]\n\n- [Point 3]\n\n'
        content = call_openrouter_text(openrouter_prompt)
        takeaway_text = ''
        bullets = []
        for l in content.splitlines():
            l = l.strip()
            if l.lower().startswith('takeaway:'):
                takeaway_text = l.split(':', 1)[1].strip()
            elif l.startswith('-') or l.startswith('*'):
                bullets.append(l.replace('-', '').replace('*', '').strip())
        title_box = slide.shapes.title
        title_box.text = slide_title
        title_para = title_box.text_frame.paragraphs[0]
        title_para.font.name = 'Montserrat'
        title_para.font.size = Pt(36)
        title_para.font.bold = True
        title_para.font.color.rgb = RGBColor(240, 217, 168)
        if takeaway_text:
            takeaway_box = slide.shapes.add_shape(1, Inches(0.8), Inches(1.8), Inches(8.4), Inches(0.9))
            takeaway_box.fill.solid()
            takeaway_box.fill.fore_color.rgb = RGBColor(28, 22, 48)
            takeaway_box.line.color.rgb = RGBColor(124, 92, 191)
            tf_takeaway = takeaway_box.text_frame
            tf_takeaway.word_wrap = True
            p_tk = tf_takeaway.paragraphs[0]
            p_tk.text = f'💡 Key Note: {takeaway_text}'
            p_tk.font.name = 'Montserrat'
            p_tk.font.size = Pt(13)
            p_tk.font.italic = True
            p_tk.font.color.rgb = RGBColor(251, 243, 255)
        if not bullets:
            continue
        content_box = slide.shapes.add_textbox(Inches(0.8), Inches(3.0), Inches(8.4), Inches(4.0))
        tf_content = content_box.text_frame
        tf_content.word_wrap = True
        for b_idx, bullet in enumerate(bullets):
            p_b = tf_content.add_paragraph() if b_idx > 0 else tf_content.paragraphs[0]
            p_b.text = f'▪  {bullet}'
            p_b.font.name = 'Montserrat'
            p_b.font.size = Pt(16)
            p_b.font.color.rgb = RGBColor(220, 215, 235)
            p_b.space_after = Pt(12)
        continue
    prs.save(filepath)

def generate_markdown_report(topic: str, doc_format: str, filepath: str):
    sections = get_dynamic_outline(topic, doc_format)
    emit_progress(f"[10%] Research Report: Compiling web resources & details on '{topic}'...")
    search_prompt = f"\n\nPerform a comprehensive, detail-rich web research on the topic: '{topic}' for compiling a '{doc_format}'.\n\nSearch for academic definitions, technical architectures, latest developments, official documentation, implementation guidelines, key statistics, and references/URLs.\n\nGather as much factual raw data and reference notes as possible.\n\nReturn the research material with references and site sources/links.\n\n"
    all_resources = call_gemini_with_search(search_prompt)
    markdown_content = f'# PROJECT REPORT ON {topic.upper()}\n\n'
    markdown_content += f'**Format:** {doc_format}\n'
    markdown_content += '**Prepared by:** Boss\n'
    markdown_content += f'**Date:** {datetime.now().strftime('%B %d, %Y')}\n\n---\n\n'
    for idx, section in enumerate(sections):
        pct = int(15 + idx / len(sections) * 80)
        emit_progress(f'[{pct}%] Research Report: Writing section {idx + 1}/{len(sections)} - {section}...')
        prompt = f'\n\nYou are an expert academic researcher and report writer. Write a comprehensive, detailed, and highly professional section titled "{section}" for a report on the topic "{topic}" (Format: {doc_format}) using the compiled web references:\n\n---\n\n{all_resources}\n\n---\n\nFormat: Use formal markdown formatting, technical language, multi-paragraph explanations, and structured lists.\n\nTarget length: Write at least 400-800 words of high-quality content. Do not use placeholders or generic text.\n\n'
        content = call_openrouter_text(prompt)
        markdown_content += f'## {section}\n\n{content}\n\n---\n\n'
    with open(filepath, 'w', encoding='utf-8') as f:
        f.write(markdown_content)

def run(query: str) -> str:
    topic_match = re.search('topic=["\\\'](.*?)["\\\']', query)
    format_match = re.search('format=["\\\'](.*?)["\\\']', query)
    topic = topic_match.group(1) if topic_match else 'General Research'
    doc_format = format_match.group(1) if format_match else 'College Project Report'
    desktop_dir = os.path.join(os.path.expanduser('~'), 'Desktop')
    if not os.path.exists(desktop_dir):
        desktop_dir = os.getcwd()
    clean_topic = re.sub('[^a-zA-Z0-9_\\- ]', '', topic).replace(' ', '_')
    clean_format = re.sub('[^a-zA-Z0-9_\\- ]', '', doc_format).replace(' ', '_')
    emit_progress(f"[0%] Research Report: Starting advanced research on '{topic}'...")
    try:
        if 'ppt' in doc_format.lower() or 'presentation' in doc_format.lower():
            filename = f'{clean_topic}_Presentation.pptx'
            filepath = os.path.join(desktop_dir, filename)
            generate_ppt_presentation(topic, filepath)
        try:
            filename = f'{clean_topic}_{clean_format}_Report.docx'
            filepath = os.path.join(desktop_dir, filename)
            generate_word_report(topic, doc_format, filepath)
        except Exception as docx_err:
            log.warning(f'DOCX generation failed, falling back to Markdown: {docx_err}')
            filename = f'{clean_topic}_{clean_format}_Report.md'
            filepath = os.path.join(desktop_dir, filename)
            generate_markdown_report(topic, doc_format, filepath)
        else:
            try:
                try:
                    os.startfile(filepath)
                except Exception as open_err:
                    log.warning(f'Could not open file automatically: {open_err}')
            except Exception as err:
                log.error(f'Failed to generate research report: {err}', exc_info=True)
                return f'Error: Failed to generate report. Details: {err}'
            emit_progress(f'[100%] Research Report: Success! Generated report saved to Desktop: {filename}')
    except Exception as err:
        log.error(f'Failed to generate research report: {err}', exc_info=True)
        return f'Error: Failed to generate report. Details: {err}'
    return f'Success: The report has been successfully generated and saved to {filepath}.'

# WARNING: Decompyle incomplete
