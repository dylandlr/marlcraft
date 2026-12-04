"""Teach the bundled Prismarine 1.33.0 browser renderer modern world heights."""
from pathlib import Path
import subprocess

VIEWER = Path(__file__).resolve().parent / 'mindcraft/node_modules/prismarine-viewer'
PATCHES = {
    'public/index.js': [
        ('for(let i=0;i<256;i+=16){', 'for(let i=-64;i<320;i+=16){', 2),
        ('if(void 0!==r&&void 0!==o)return h&&(h.dispose(),h=null),void u.setFirstPersonCamera(t,r,o);',
         ('if(new URLSearchParams(location.search).get("perspective")==="third"){'
          'const n=t.y+1.4;if(s){const i=Number.isFinite(r)?r:0;'
          'u.camera.position.set(t.x+Math.sin(i)*2.2,t.y+2.2,t.z+Math.cos(i)*2.2),s=!1}'
          'else{u.camera.position.x+=t.x-h.target.x,u.camera.position.y+=n-h.target.y,'
          'u.camera.position.z+=t.z-h.target.z}'
          'return h.target.set(t.x,n,t.z),h.update(),void 0}'
          'if(void 0!==r&&void 0!==o)return h&&(h.dispose(),h=null),void u.setFirstPersonCamera(t,r,o);'), 1),
    ],
    'public/worker.js': [
        ('i.sections[Math.floor(a/16)]', 'i.sections[Math.floor((a-(i.minY??0))/16)]', 1),
        ('l.sections[Math.floor(n/16)]', 'l.sections[Math.floor((n-(l.minY??0))/16)]', 1),
        ('g.position.y<0)continue', 'g.position.y<-64)continue', 1),
        ('n.position.y<0)continue', 'n.position.y<-64)continue', 1),
        ('const e=n.getBlock(l);e.isCube=', 'const raw=n.getBlock(l),e=raw.constructor.fromStateId(self.minecraftViewerStateMap[o]??o,n.getBiome(l));e.isCube=', 1),
    ],
}

for file, patches in PATCHES.items():
    path = VIEWER / file
    content = path.read_text()
    for old, new, count in patches:
        if content.count(new) == count:
            continue
        if content.count(old) != count:
            raise ValueError(f'Unexpected {file} bundle. Check the installed viewer version.')
        content = content.replace(old, new)
    if file == 'public/worker.js' and not content.startswith('self.minecraftViewerStateMap='):
        root = VIEWER.parents[2]
        node = root / 'runtime/node-v22.22.0-linux-x64/bin/node'
        mapping = subprocess.check_output([str(node), '-e', r'''
const registry = require('minecraft-data');
const input = registry('1.21.6');
const output = registry('1.21.4');
const map = [];
for (const block of input.blocksArray) {
    const target = output.blocksByName[block.name];
    const matching = target && JSON.stringify(block.states) === JSON.stringify(target.states);
    for (let state = block.minStateId; state <= block.maxStateId; state++) {
        map[state] = matching ? target.minStateId + state - block.minStateId
            : target?.defaultState ?? output.blocksByName.stone.defaultState;
    }
}
process.stdout.write(JSON.stringify(map));
'''], cwd=root / 'mindcraft', text=True)
        content = 'self.minecraftViewerStateMap=' + mapping + ';\n' + content
    partial = path.with_suffix('.tmp')
    partial.write_text(content)
    partial.replace(path)
