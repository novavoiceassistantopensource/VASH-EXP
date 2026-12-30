'''
core/ai/tools_runner.py — Sandboxed asynchronous tool executor and confirmation generator.
'''

import os
import re
import json
import uuid
import asyncio
import logging
from typing import (Optional, List, Tuple, Any, Dict)
from datetime import datetime
from core.tools.executor import is_silent, extract_all_tools
from core.tools.registry import ToolRegistry
from core.bridge.emitters import async_bridge_emit
from core.context.session_context import get_session, VoiceState
log = logging.getLogger('Core.AI.Tools')

def is_rich_data_tool(t: str) -> bool:
    '''Returns True if the tool fetches information that Gemini must read/synthesize to the user.'''

    t_clean = t.strip().lower()
    prefix = t_clean.split(':')[0] if ':' in t_clean else t_clean.split('|')[0]
    prefix = prefix.strip()
    rich_prefixes = {'agent', 'brief', 'search', 'vision', 'youtube', 'briefing', 'converter', 'pdf_reader', 'trade_info', 'virus_scan', 'edge_search', 'read_screen', 'web_scraper', 'shop_analyze', 'google_search', 'video_summary', 'website_maker', 'analyze_vision', 'computer_agent', 'shop_assistant', 'research_report'}
    if prefix in rich_prefixes:
        return True
    if prefix == 'process' and 'close' not in t_clean:
        return True
    if prefix == 'network' and 'list' in t_clean:
        return True
    if prefix == 'excel' and 'open' not in t_clean:
        return True
    return False

def is_deterministic_fast_action(t: str) -> bool:
    '''Returns True if the tool is an instant, deterministic UI or system action.'''

    t_clean = t.strip().lower()
    prefix = t_clean.split(':')[0] if ':' in t_clean else t_clean.split('|')[0]
    prefix = prefix.strip()
    fast_prefixes = {'app', 'key', 'lock', 'open', 'type', 'click', 'media', 'power', 'avatar', 'scroll', 'volume', 'desktop', 'lock_pc', 'network', 'process', 'open_app', 'whatsapp', 'brightness', 'show_desktop', 'set_wallpaper', 'screen_monitor'}
    if prefix in fast_prefixes:
        return True
    if t_clean.startswith('file_op:'):
        return True
    return False

def get_deterministic_confirmation(tool_str: str, result_str: str) -> str:
    '''Generates natural, concise confirmation based on tool result.'''

    t_clean = tool_str.strip()
    t_lower = t_clean.lower()
    res = (result_str or '').strip()
    if t_lower.startswith('open_app:') or t_lower.startswith('app:') or t_lower.startswith('open:'):
        parts = t_clean.split(':', 1)
        app_target = parts[1].strip() if len(parts) > 1 else 'App'
        app_display = app_target.capitalize() if app_target.islower() else app_target
        return f'{app_display} is open.'
    if t_lower in ('show_desktop', 'desktop'):
        return 'Showing desktop.'
    if t_lower.startswith('desktop:maximize'):
        return 'Window maximized.'
    if t_lower.startswith('desktop:minimize'):
        return 'Window minimized.'
    if t_lower.startswith('volume:'):
        nums = re.findall('\\d+', res)
        if nums:
            return f'Volume set to {nums[0]}%.'
        return 'Volume adjusted.'
    if t_lower.startswith('brightness:'):
        nums = re.findall('\\d+', res)
        if nums:
            return f'Brightness set to {nums[0]}%.'
        return 'Brightness adjusted.'
    if t_lower.startswith('process:close'):
        parts = t_clean.split('|')
        app_name = parts[1].strip() if len(parts) > 1 else 'Application'
        return f'{app_name} closed.'
    if t_lower.startswith('whatsapp:'):
        if 'sent' in res.lower() or 'bhej' in res.lower():
            return 'Message sent on WhatsApp.'
        return 'WhatsApp updated.'
    return res

async def execute_tool_action_async(tool_str: str, correlation_id: Optional[str]=None) -> Tuple[str, Optional[str]]:
    '''Runs a single tool action asynchronously with timeout and cancellation.'''

    session = get_session()
    session.tool_executing = True
    session.tool_cancel_flag.clear()
    try:
        t_clean = tool_str.strip()
        log.info(f'⚡ [TOOL RUNNER] Executing: {t_clean}')
        is_long_task = t_clean.lower().startswith(('agent:', 'computer_agent:'))
        task_timeout = 180.0 if is_long_task else 35.0
        try:
            raw_result = await asyncio.wait_for(asyncio.to_thread(ToolRegistry.handle_tool, t_clean), timeout=task_timeout)
        except Exception as e:
            log.error(f'Tool execution exception in {tool_str}: {e}')
            try:
                try:
                    return f'Error executing tool: {e}', None
                except asyncio.TimeoutError:
                    log.error(f'🛑 [TOOL TIMEOUT] {t_clean} timed out after {task_timeout}s.')
                    raw_result = f'Tool execution timed out: {t_clean}'
            finally:
                session.tool_executing = False
        else:
            res_str = str(raw_result).strip() if raw_result is not None else ''
    except Exception as e:
        log.error(f'Tool execution exception in {tool_str}: {e}')
        try:
            return f'Error executing tool: {e}', None
        finally:
            session.tool_executing = False
    session.tool_executing = False
    return res_str, None

async def run_tools_background(tools: List[str], current_accumulated_text: str='', gemini_session: Any=None):
    '''Processes sequence of tools emitted during a turn with smart speech deduplication.'''

    session = get_session()
    if not tools and not current_accumulated_text:
        return
    from core.tools.common.briefing import get_assistant_name, get_target_user_name
    prod_name = getattr(gemini_session, 'product_name', None) or os.getenv('ACTIVE_PRODUCT') or get_assistant_name()
    prod_lower = (prod_name or '').lower()
    if prod_lower == 'nova':
        from core.task_orchestrator import (get_task_orchestration_engine, PlanValidator, raw_tools_to_task_plan, TaskStatus)
        engine = get_task_orchestration_engine()
        session.tool_executing = True
        try:
            plan = None
            if current_accumulated_text:
                plan, parse_errs = PlanValidator.parse_and_validate(current_accumulated_text)
                if not plan:
                    h_plan, _ = PlanValidator.parse_and_validate_receding_horizon(current_accumulated_text)
                    if h_plan:
                        log.info('📋 [PLAN CREATED] Assistant ne ye plan banaya hai:')
                        log.info(f'   Task ID    : {h_plan.task_id} | Main Goal: {h_plan.main_goal}')
                        log.info(f'   Subgoal    : {h_plan.current_subgoal}')
                        log.info(f'   Actions    : {len(h_plan.actions)} step(s)')
                        for idx, act in enumerate(h_plan.actions, 1):
                            log.info(f"     Step {idx} [{act.action_id}]: {act.tool}.{act.operation} -> args={act.arguments} | expected='{act.expected_state}'")
                        report, final_resp = await engine.closed_loop.run_closed_loop_task(user_request=h_plan.main_goal, honorific=os.getenv('HONORIFIC', 'Sir'), initial_plan=h_plan)
                        if gemini_session and hasattr(gemini_session, 'send_text'):
                            await gemini_session.send_text(f"[TASK COMPLETE: {report.task_id}] Goal: '{report.goal}'. Status: {report.status.value}. Spoken outcome: '{final_resp}'")
                        session.tool_executing = False
                        return
                from core.ai.gemini_live import has_json_plan_in_text
                if parse_errs and not plan and has_json_plan_in_text(current_accumulated_text):
                    log.warning(f'⚠️ [NOVA ORCHESTRATOR] Malformed or invalid plan in text: {parse_errs}')
            if plan is None:
                if tools:
                    if len(tools) > 1:
                        log.info(f'🛡️ [STRICT 1-STEP MICRO-PLANNING] Assistant emitted {len(tools)} tool tags at once. Policy strictly requires 1 atomic step per turn so screen analysis can inspect the outcome before deciding the next step. Keeping Step 1 ({tools[0]}) only.')
                        tools = tools[:1]
                    active_task_goal = getattr(session, 'current_task_goal', '') or ''
                    inferred_goal = active_task_goal
                    if not inferred_goal:
                        last_user_req = getattr(session, 'last_user_request', '') or ''
                        if last_user_req and len(last_user_req) > 3:
                            inferred_goal = last_user_req
                        else:
                            for h in reversed(getattr(session, 'history', [])):
                                if h.get('role') != 'user':
                                    continue
                                if not h.get('content'):
                                    continue
                                if not len(h['content'].strip()) > 3:
                                    continue
                                inferred_goal = h['content'].strip()
                                break
                        if not inferred_goal:
                            derived_purposes = []
                            for t in tools:
                                t_low = t.lower()
                                if 'click' in t_low or 'double_click' in t_low:
                                    parts = [p.strip() for p in re.sub('^\\[?TOOL:\\s*', '', t, flags=re.IGNORECASE).split(':')[-1].split('|') if p.strip()]
                                    tgt = [p for p in parts if p.lower() in ('single', 'double', 'right') if not re.match('^\\d+,\\d+$', p)]
                                    if tgt:
                                        derived_purposes.append(f'Open {tgt[0]}')
                                        continue
                                    derived_purposes.append(f'Click target ({t})')
                                    continue
                                if 'chrome' in t_low:
                                    derived_purposes.append('Chrome operation')
                                    continue
                                if 'notepad' in t_low:
                                    derived_purposes.append('Notepad operation')
                                    continue
                                if 'ctrl+shift+delete' in t_low:
                                    derived_purposes.append('Clear browsing data')
                                    continue
                                if 'type:' in t_low:
                                    derived_purposes.append('Type input')
                                    continue
                                if 'press_key:' not in t_low:
                                    continue
                                derived_purposes.append(f'Key action ({t})')
                                continue
                            inferred_goal = '; '.join(derived_purposes) if derived_purposes else 'User desktop request'
                    plan = raw_tools_to_task_plan(tools, goal=inferred_goal)
                    val_res = PlanValidator.validate_plan(plan)
                    if not val_res.valid:
                        log.error(f'❌ [NOVA ORCHESTRATOR] Tool plan validation rejected: {val_res.errors}')
                        if gemini_session and hasattr(gemini_session, 'send_text'):
                            await gemini_session.send_text(f'[ORCHESTRATOR ERROR]: Tool execution plan rejected: {', '.join(val_res.errors)}')
                        session.tool_executing = False
                        return
                    if val_res.plan:
                        plan = val_res.plan
        except Exception as ex:
            log.error(f'❌ [NOVA ORCHESTRATOR] Exception in orchestrated execution: {ex}', exc_info=True)
        if plan:
            if getattr(session, 'current_task_goal', None) and session.current_task_goal:
                plan.goal = session.current_task_goal
            elif plan.goal:
                session.start_task(plan.goal)
                plan.goal = session.current_task_goal or plan.goal
            if len(plan.steps) > 1:
                log.info(f'🛡️ [STRICT 1-STEP MICRO-PLANNING] Assistant generated {len(plan.steps)} steps at once. Policy strictly requires 1 atomic step per turn so screen analysis can verify before continuing. Executing Step 1 ({plan.steps[0].tool}) only; remaining steps must be decided based on fresh screen state.')
                plan.steps = plan.steps[:1]
            log.info('📋 [PLAN CREATED] Assistant ne ye plan banaya hai:')
            log.info(f'   Task ID    : {plan.task_id} | Goal: {plan.goal}')
            log.info(f'   Total Steps: {len(plan.steps)}')
            for idx, step in enumerate(plan.steps, 1):
                log.info(f"     Step {idx} [{step.step_id}]: {step.tool} -> args={step.arguments} | purpose='{step.purpose}'")
            from core.bridge.emitters import safe_bridge_emit
            effective_goal = session.current_task_goal or plan.goal
            first_step_summary = f'{plan.steps[0].tool} -> {plan.steps[0].arguments}' if plan.steps else 'Action'
            safe_bridge_emit('taskUpdate', {'task_id': plan.task_id, 'goal': effective_goal, 'status': 'executing', 'step_summary': first_step_summary})
            log.info(f"🛡️ [NOVA ORCHESTRATOR] Executing validated plan '{plan.task_id}' ({len(plan.steps)} steps) sequentially.")
            report = await engine.executor.execute_plan(plan)
            log.info(f'📊 [NOVA ORCHESTRATOR] Execution finished with status: {report.status.value}')
            step_obj = plan.steps[0] if plan.steps else None
            active_app = 'Desktop'
            active_win = 'Desktop'
            dialogs = []
            visible_targets_str = 'None'
            focused_text = None
            try:
                from core.task_orchestrator.observer import get_visual_task_observer
                observer = get_visual_task_observer()
                obs = observer.capture_observation(take_screenshot=False, force_fresh=True)
                active_app = obs.active_application
                active_win = obs.current_location
                dialogs = obs.dialogs
                focused_text = getattr(obs, 'focused_text', None)
                if obs.visible_targets:
                    t_summaries = []
                    for t in obs.visible_targets[:20]:
                        pos = t.position or {}
                        px, py = pos.get('x', '?'), pos.get('y', '?')
                        t_summaries.append(f"'{t.label}' ({t.type} at {px},{py})")
                    visible_targets_str = ', '.join(t_summaries)
                log.info('👁️ [SCREEN ANALYSIS] Post-Step Execution Screen State:')
                log.info(f'   Active App   : {active_app}')
                log.info(f"   Active Window: '{active_win}'")
                if focused_text:
                    log.info(f"   Focused Text : '{focused_text[:120]}...'")
                if dialogs:
                    log.info(f'   Open Dialogs : {dialogs}')
                if visible_targets_str != 'None':
                    log.info(f'   Visible UI   : {visible_targets_str}')
            except Exception as ex_obs:
                log.debug(f'Screen observation fetch error: {ex_obs}')
            user_target = get_target_user_name('Nova')
            honorific = os.getenv('HONORIFIC', 'Sir')
            step_obj = plan.steps[0] if plan.steps else None
            step_summary = f'{step_obj.tool} -> {step_obj.arguments}' if step_obj else 'Action'
            if len(plan.steps) > 1:
                step_summary = f'{len(plan.steps)} steps executed: ' + '; '.join((f'{s.tool}({s.arguments})' for s in plan.steps))
            steps_breakdown = []
            for idx, s in enumerate(report.completed_steps, 1):
                ev = s.evidence or s.result or 'Executed'
                v_str = 'VERIFIED' if s.verification_passed else 'UNVERIFIED'
                steps_breakdown.append(f'  * Step {idx} [{s.step_id}] ({s.tool}): Status=COMPLETED ({v_str}) | {ev}')
            for idx, s in enumerate(report.failed_steps, 1):
                steps_breakdown.append(f'  * Step {idx} [{s.step_id}] ({s.tool}) FAILED: {s.error}')
            for idx, s in enumerate(report.skipped_steps, 1):
                steps_breakdown.append(f'  * Step {idx} [{s.step_id}] ({s.tool}) SKIPPED: {s.error}')
            steps_detail_str = '\n'.join(steps_breakdown) if steps_breakdown else f'  * {step_summary}'
            if report.completed_steps:
                pass
            step_verified = all((s.verification_passed for s in report.completed_steps)) and not report.failed_steps
            step_flag_str = '✓ STEP COMPLETE & VERIFIED ON SCREEN' if step_verified else '⚠️ STEP UNVERIFIED OR FAILED'
            current_step_num = session.advance_task_step(step_summary, verified=step_verified, evidence=steps_detail_str)
            goal_verified = report.final_verification_passed
            goal_status_str = '✓ MAIN GOAL VISUALLY CONFIRMED ON SCREEN' if goal_verified else '⏳ NOT YET ACHIEVED ON SCREEN (Work In Progress)'
            is_search_context = any((term in (active_app + ' ' + active_win).lower() for term in ('search', 'start', 'cortana'))) or step_obj and step_obj.tool == 'type' and any((term in (active_app + ' ' + active_win).lower() for term in ('search', 'start', 'cortana')))
            search_advice = ''
            if is_search_context:
                typed_txt = ''
                if step_obj and step_obj.tool == 'type':
                    args = step_obj.arguments if isinstance(step_obj.arguments, dict) else {}
                    typed_txt = args.get('text', '')
                search_advice = f"\n💡 [WINDOWS SEARCH LAUNCH CONTEXT]:\nSearch / Start menu is active. You have typed '{typed_txt}' into Windows Search.\n- IF IN SEARCH BOX / LAUNCHING APP: Windows highlights the Best Match. Emit [TOOL:press_key:enter] NOW for Step {current_step_num + 1}!\n- (If a different specific result is visible in UI elements below that needs selecting, click it directly or press down arrow: [TOOL:press_key:down]).\n"
            app_win_combined = (active_app + ' ' + active_win).lower()
            effective_goal_str = (session.current_task_goal or plan.goal or '').lower()
            is_whatsapp_context = 'whatsapp' in app_win_combined or 'whatsapp' in effective_goal_str
            whatsapp_advice = ''
            if is_whatsapp_context:
                typed_txt = ''
                last_tool = step_obj.tool if step_obj else ''
                if step_obj and step_obj.tool == 'type':
                    args = step_obj.arguments if isinstance(step_obj.arguments, dict) else {}
                    typed_txt = args.get('text', '')
                has_no_search_results = any((w in (visible_targets_str + ' ' + steps_detail_str).lower() for w in ('no chats', 'no contacts', 'no messages found', 'no results found', 'no results')))
                if has_no_search_results:
                    whatsapp_advice = f"\n⚠️ [WHATSAPP SEARCH FAILED - 0 CONTACTS FOUND]:\nScreen explicitly shows: 'No chats, contacts or messages found' for '{typed_txt}'.\nCAUSE: The search bar had leftover text from earlier or query was corrupted (e.g. '{typed_txt}').\n- DO NOT emit press_key:down or enter! There are NO search results on screen to select!\n- RECOVERY STEP: Emit [TOOL:press_key:ctrl+a] then [TOOL:press_key:backspace] to clear the dirty search bar, then re-type the exact clean contact name!\n"
                elif 'ctrl+f' in str(step_summary).lower():
                    whatsapp_advice = '\n💡 [WHATSAPP SEARCH BAR FOCUSED - VERIFY IF CLEAR IN IMAGE]:\nSearch bar is now focused. LOOK AT THE SCREEN IMAGE:\n- Inspect the search bar: Is it already empty or clean?\n- If ALREADY empty (or user cleared it), DO NOT press ctrl+a or backspace! Emit [TOOL:type:<recipient_name>].\n- If and only if it actually contains leftover text, clear it: [TOOL:press_key:ctrl+a] then [TOOL:press_key:backspace].\n'
                elif 'ctrl+a' in str(step_summary).lower():
                    whatsapp_advice = '\n💡 [TEXT SELECTION PERFORMED - VERIFY FIELD IN IMAGE]:\nYou pressed ctrl+a. LOOK AT THE SCREEN IMAGE:\n- Check if text is currently highlighted in the field and needs deleting. If yes, emit [TOOL:press_key:backspace].\n- CRITICAL: If the field is ALREADY empty or user already cleared it, DO NOT press backspace! Proceed directly to typing or clicking your target!\n'
                elif 'backspace' in str(step_summary).lower():
                    whatsapp_advice = '\n💡 [BACKSPACE EXECUTED - VERIFY FIELD EMPTY IN IMAGE]:\nInspect the screen image: Verify the search/input field is clean, then proceed to typing or selecting target.\n'
                elif 'click' in str(step_summary).lower():
                    whatsapp_advice = f"\n💡 [CLICK EXECUTED - VERIFY ELEMENT STATE IN IMAGE]:\nYou executed a click action ({step_summary}). LOOK AT THE SCREEN IMAGE:\n- Verify if the clicked target (e.g. 'Unread' filter button, contact, chat) responded, became active, or highlighted.\n- Check if the goal '{session.current_task_goal or plan.goal}' is now achieved on screen.\n"
                elif last_tool == 'type':
                    if any((w in effective_goal_str for w in ('bhejo', 'send', 'message', 'msg'))):
                        whatsapp_advice = f"\n💡 [WHATSAPP SEARCH RESULTS VERIFICATION]:\nYou typed '{typed_txt}' in WhatsApp Search. LOOK AT THE SCREEN RESULTS:\n- Check if matching contact '{typed_txt}' is displayed in search results below.\n- If contact is visible: emit [TOOL:press_key:down] or [TOOL:click|{typed_txt}] to highlight it, then [TOOL:press_key:enter] to open the chat thread!\n- If screen shows 'No chats/contacts found': DO NOT press down/enter! Clear the search bar with ctrl+a -> backspace and re-type cleanly!\n"
                    elif 'down' in str(step_summary).lower() and 'whatsapp' in app_win_combined:
                        whatsapp_advice = f'\n💡 [WHATSAPP CONTACT HIGHLIGHTED]:\nYou navigated down to highlight the contact in search results. Emit [TOOL:press_key:enter] for Step {current_step_num + 1} to open the chat thread!\n'
                    elif 'enter' in str(step_summary).lower() and 'whatsapp' in app_win_combined and not goal_verified:
                        whatsapp_advice = f'\n💡 [WHATSAPP CHAT THREAD OPENED - VERIFY RECIPIENT HEADER]:\nInspect the chat header at the top of the chat area. Verify it shows the intended recipient name.\nIf verified, emit [TOOL:type:<your message>] for Step {current_step_num + 1} into the message box!\n'
                for wrong_kw in ('ankit singh (you)', 'message yourself', '(you)'):
                    if wrong_kw not in visible_targets_str.lower():
                        continue
                    try:
                        if any((k in effective_goal_str for k in ('yourself', 'ankit'))):
                            continue
                    except Exception as ex:
                        log.error(f'❌ [NOVA ORCHESTRATOR] Exception in orchestrated execution: {ex}', exc_info=True)
            safe_bridge_emit('taskStep', {'task_id': plan.task_id, 'goal': effective_goal, 'step_num': current_step_num, 'step_summary': step_summary, 'status': 'verified' if step_verified else 'failed' if report.failed_steps else 'executing', 'verified': step_verified, 'goal_verified': goal_verified, 'active_app': active_app, 'active_window': active_win})
            if goal_verified:
                safe_bridge_emit('taskUpdate', {'task_id': plan.task_id, 'goal': effective_goal, 'status': 'completed', 'message': f'Confirmed on screen: {active_win}'})
            if gemini_session and hasattr(gemini_session, 'send_text'):
                feedback = ''.join(['[TASK EXECUTION REPORT & STEP ', f'{current_step_num}', ' SCREEN ANALYSIS FEEDBACK]\n[SYSTEM DIRECTIVE & REAL-TIME SCREEN IMAGE ANALYSIS FOR NOVA]:\nStep ', f'{current_step_num}', ' [', f'{step_summary}', '] has just finished executing.\n- Step Verification Status: ', f'{step_flag_str}', '\n- Verification Details: ', f'{steps_detail_str}', "\n- An immediate fresh screen frame has been delivered to your live visual feed!\n\n🎯 OVERARCHING USER GOAL  : '", f'{session.current_task_goal or plan.goal}', "'\n- Visual Goal Verification: ", f'{goal_status_str}', '\n\n👁️ OBSERVER TELEMETRY (BACKGROUND SENSORS):\n- Active Application : ', f'{active_app}', "\n- Active Window Title: '", f'{active_win}', "'\n", f'{f'- Active Document/Editor Text: {focused_text!r}' + chr(10) if focused_text else ''}', '- Open Dialogs       : ', f'{dialogs if dialogs else 'None'}', '\n- Visible UI Elements: ', f'{visible_targets_str}', '\n', f'{search_advice}', '\n', f'{whatsapp_advice}', '\n━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n🚨 MANDATORY CLOSED-LOOP VISUAL INSPECTION DIRECTIVE (IMAGE FIRST!):\n━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n1. CHECK STEP COMPLETION: Check whether Step ', f'{current_step_num}', " completed or not based on the Screen Analysis and live image delivered.\n2. VERIFY THE PREVIOUS STEP IN THE IMAGE:\n   - If last step was to CLICK an element (e.g. 'Unread' filter button, tab, contact, icon):\n     * Check: Did that element get clicked? Did its visual state change (highlighted/selected)? Did the view update?\n   - If last step was to CLEAR or DELETE text (or if the user asked to clear something):\n     * LOOK AT THE TARGET INPUT / SEARCH BOX IN THE IMAGE!\n     * If it is ALREADY EMPTY (or the user manually cleared it, or the text is already gone):\n       -> DO NOT emit 'ctrl+a' or 'backspace'! The field is ALREADY clear!\n       -> Continuing pre-planned clear steps on an already-empty field is STRICTLY FORBIDDEN!\n   - If editing a document or text editor (e.g. Notepad):\n     * NEVER blindly type at current cursor position! That causes duplicate sentences!\n     * Select all ('ctrl+a') then type the complete corrected sentence to cleanly replace.\n   - If user goal was reading, inspecting, or proofreading text, STOP TOOLS! Speak the answer in voice now citing what you see on screen.\n3. DECIDE NEXT ACTION STRICTLY FROM CURRENT VISUAL REALITY:\n   - Do NOT blindly follow a fixed robotic script!\n   - Based on what is FACTUALLY visible in the image right now:\n     * Is the overarching goal ('", f'{session.current_task_goal or plan.goal}', "') already fulfilled on screen? (e.g. unread messages are now visible, or message sent, or app open)\n       -> If YES: DO NOT emit any tool tags or JSON plans! Speak a warm, cultured verbal confirmation to ", f'{user_target}', ' as Nova citing what you see on screen.\n     * If NOT yet fulfilled:\n       -> Plan and emit the NEXT STEP (Step ', f'{current_step_num + 1}', ') now. Emit ONLY the single next atomic step needed.'])
                await gemini_session.send_text(feedback)
            if goal_verified:
                session.clear_task()
            session.tool_executing = False
            return
        try:
            whatsapp_advice += f"\n🚨 [CRITICAL RECIPIENT CHAT HEADER SAFETY WARNING]:\nActive chat header on screen is '{wrong_kw.title()}'. Target recipient is NOT open!\nSTRICTLY FORBIDDEN to type message or press enter into this chat! That will send message to {user_target} instead!\nYou MUST search for and open the intended recipient chat first.\n"
            # WARNING: break outside loop (unrecovered structure)
        finally:
            session.tool_executing = False
            try:
                pass
            except Exception as ex:
                log.error(f'❌ [NOVA ORCHESTRATOR] Exception in orchestrated execution: {ex}', exc_info=True)
        return
    session.tool_executing = True
    try:
        try:
            spoken_in_turn1 = re.sub('\\[TOOL\\s*:\\s*.*?\\]', '', current_accumulated_text, flags=re.IGNORECASE | re.DOTALL).strip()
            already_spoke = len(spoken_in_turn1) > 8
            for t in tools:
                res, img = await execute_tool_action_async(t)
                t_lower = t.strip().lower()
                if is_silent(t):
                    continue
                if not res:
                    continue
                is_error = any((err_word in res.lower() for err_word in ('error', 'failed', 'nahi mila', 'timed out', 'exception')))
                is_rich = is_rich_data_tool(t)
                should_inject = is_rich or is_error or not already_spoke
                if should_inject and gemini_session and hasattr(gemini_session, 'send_text'):
                    from core.tools.common.briefing import get_assistant_name, get_target_user_name
                    prod_name = getattr(gemini_session, 'product_name', None) or get_assistant_name()
                    user_target = get_target_user_name(prod_name)
                    prod_lower = prod_name.lower()
                    if t_lower.startswith('briefing') or t_lower.startswith('brief'):
                        if prod_lower == 'nova':
                            inst_text = f'Deliver the complete daily briefing report above aloud in your refined, articulate gentleman Nova voice to {user_target} as your single spoken response. Follow all 5 stages from greeting to dynamic weather care, news storytelling with transitions, diagnostics, and closing. Speak the entire briefing aloud from start to finish.'
                        elif prod_lower == 'eleven':
                            inst_text = f'Deliver the complete daily briefing report above aloud in your sharp, charismatic chief-of-staff voice to {user_target} as Eleven. Follow all 5 stages smoothly and speak the entire briefing aloud from start to finish.'
                        else:
                            inst_text = f'Deliver the complete daily briefing report above aloud in your warm, energetic, companion voice to {user_target} as MJ. Follow all 5 stages warmly and speak the entire briefing aloud from start to finish.'
                        msg = f'[TOOL RESULT for {t}]:\n{res}\n\nInstruction: {inst_text}'
                    elif is_rich:
                        msg = f"[TOOL RESULT for {t}]:\n{res}\n\nInstruction: Based on the real-time tool data above, answer {user_target}'s request directly in your natural, concise voice."
                    else:
                        msg = f'[TOOL RESULT for {t}]: {res}\n\nInstruction: Give {user_target} one natural, concise spoken confirmation sentence confirming that this action was completed successfully.'
                    log.info(f"📤 [TOOL RUNNER] Sending tool result back to Gemini Live for '{t}' (is_rich={is_rich}, already_spoke={already_spoke})...")
                    await gemini_session.send_text(msg)
                    continue
                log.info(f"⚡ [TOOL RUNNER] Fast action '{t}' completed. Skipping duplicate 2nd response (already spoke in Turn 1: '{spoken_in_turn1}').")
                continue
        finally:
            pass
    finally:
        session.tool_executing = False

