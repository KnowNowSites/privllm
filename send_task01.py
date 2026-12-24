import httpx, pathlib, json, time

k = pathlib.Path(r'C:\Users\hamza\AppData\Local\PrivLLM\.supervisor_key').read_text().strip()
sid = '5be250d8-4c40-4f45-b0d2-657f667053a9'
prompt = pathlib.Path(r'C:\Dev\privllm\task03.txt').read_text(encoding='utf-8')

print(f'sending {len(prompt)} chars to session {sid}...')
t0 = time.time()
with httpx.Client(timeout=1800.0) as c:
    r = c.post(
        f'http://127.0.0.1:8079/harness/sessions/{sid}/turn',
        params={'message': prompt},
        headers={'Authorization': f'Bearer {k}'},
    )
print(f'status: {r.status_code}   ({time.time()-t0:.0f}s)')
data = r.json()
print('error:', data.get('error'))
print('finish_reason:', data.get('finish_reason'))
print('turns:', data.get('turns'))
print('auto_continuations:', data.get('auto_continuations'))
print('server_ctx:', data.get('server_ctx'))
print('context_limit:', data.get('context_limit'))
print('last_prompt_tokens:', data.get('last_prompt_tokens'))
print('tool_calls:', len(data.get('tool_calls', [])))
print()
print('--- response (first 2000 chars) ---')
print((data.get('response') or '')[:2000])
print()
print('--- tool call names in order ---')
for i, tc in enumerate(data.get('tool_calls', []), 1):
    print(f'{i:2d}. {tc["name"]}({list(tc["args"].keys())})')










