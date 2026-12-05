#!/usr/bin/env python3
"""Compile every F# snippet in index.html against Avalonia 12.2.1 and FuncUI 2.0.0.

  python3 check-fsharp.py [work-dir]        (default: ~/avfunc-check; needs node and the dotnet SDK)

Reads the slides (S) from index.html, writes them into a scratch project (Layout.fs and Program.fs exactly as
shown on the setup slides, plus one function per layout snippet) and runs `dotnet build`. Exit 0 means every
snippet on the slides compiles. Terminal and project-file snippets are not checked.
"""
import json, os, re, subprocess, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
WORK = Path(sys.argv[1] if len(sys.argv) > 1 else Path.home() / 'avfunc-check')

src = (HERE / 'index.html').read_text(encoding='utf-8')
script = src[src.index('<script>') + 8:src.index('/* ============================================================\n   Engine')]
js = script + '\nconsole.log(JSON.stringify(S.map(s => ({t: s.t, code: s.code || null, lang: s.lang || "fsharp", file: s.file || null}))));'
slides = json.loads(subprocess.run(['node', '-e', js], capture_output=True, text=True, check=True).stdout)

layout = program = entry = None
decls, exprs = [], []
for n, s in enumerate(slides, 1):
    if not s['code'] or s['lang'] != 'fsharp':
        continue
    if s['file'] == 'Layout.fs': layout = s['code']
    elif s['file'] == 'Program.fs': program = s['code']
    elif s['file'] == 'Program.fs#2': entry = s['code']
    elif s['code'].lstrip().startswith('let '): decls.append(s['code'])
    else: exprs.append((n, s['code']))
assert layout and program and entry, 'setup slides not found'
program = re.sub(r'module Entry =.*\Z', entry, program, flags=re.S)   # the F12 slide replaces Entry

indent = lambda c, k: '\n'.join((' ' * k + l) if l.strip() else l for l in c.split('\n'))
snippets = ['namespace AvLayout', '', 'open Avalonia.Controls', 'open Avalonia.Controls.Primitives', 'open Avalonia.FuncUI',
            'open Avalonia.FuncUI.DSL', 'open Avalonia.FuncUI.Types', 'open Avalonia.Layout', 'open Avalonia.Media', 'open AvLayout.Layout', '',
            'module Snippets =']
for d in decls: snippets += [indent(d, 4), '']
for n, c in exprs: snippets += [f'    let slide{n} () : IView =', indent(c, 8), '        :> IView', '']

WORK.mkdir(parents=True, exist_ok=True)
(WORK / 'Layout.fs').write_text(layout + '\n')
(WORK / 'Snippets.fs').write_text('\n'.join(snippets) + '\n')
(WORK / 'Program.fs').write_text(program + '\n')
(WORK / 'AvLayout.fsproj').write_text('''<Project Sdk="Microsoft.NET.Sdk">
  <PropertyGroup>
    <OutputType>WinExe</OutputType>
    <TargetFramework>net11.0</TargetFramework>
  </PropertyGroup>
  <ItemGroup>
    <Compile Include="Layout.fs" />
    <Compile Include="Snippets.fs" />
    <Compile Include="Program.fs" />
  </ItemGroup>
  <ItemGroup>
    <PackageReference Include="Avalonia" Version="12.2.1" />
    <PackageReference Include="Avalonia.Desktop" Version="12.2.1" />
    <PackageReference Include="Avalonia.Themes.Fluent" Version="12.2.1" />
    <PackageReference Include="Avalonia.FuncUI" Version="2.0.0" />
    <PackageReference Include="Avalonia.FuncUI.Elmish" Version="2.0.0" />
    <PackageReference Include="Elmish" Version="5.0.2" />
    <PackageReference Include="AvaloniaUI.DiagnosticsSupport" Version="2.2.3">
      <IncludeAssets Condition="'$(Configuration)' != 'Debug'">None</IncludeAssets>
      <PrivateAssets Condition="'$(Configuration)' != 'Debug'">All</PrivateAssets>
    </PackageReference>
  </ItemGroup>
</Project>
''')
print(f'{len(exprs)} layout snippets, {len(decls)} helper block(s), setup files written to {WORK}')
sys.exit(subprocess.run(['dotnet', 'build', '-c', 'Debug', '--nologo', '-v', 'q'], cwd=WORK).returncode)
