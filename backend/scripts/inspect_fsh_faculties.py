import openpyxl

wb = openpyxl.load_workbook(r'backend/data/institutions/FLABS/workspaces/FSH Faculty Details- As on June 2026 (1).xlsx', data_only=True)
ws = wb['FSH']
depts = {}
for r in range(5, ws.max_row+1):
    d = ws.cell(r, 2).value
    name = ws.cell(r, 3).value
    code = ws.cell(r, 4).value
    desig = ws.cell(r, 5).value
    mail = ws.cell(r, 10).value
    if d and name:
        d_str = str(d).strip()
        if d_str not in depts:
            depts[d_str] = []
        depts[d_str].append({
            'name': str(name).strip(),
            'code': str(code).strip() if code else '',
            'desig': str(desig).strip() if desig else '',
            'email': str(mail).strip() if mail else ''
        })

print(f'Total department groups found: {len(depts)}')
for k, v in sorted(depts.items()):
    sample = f"{v[0]['name']} ({v[0]['desig']})" if v else ""
    print(f"  {k} ({len(v)} faculty): {sample}")
