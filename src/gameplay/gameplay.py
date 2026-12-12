"""Merge gameplay options into the effective Switch player pack."""
from pathlib import Path
import io
import sys
import oead
from rstb import ResourceSizeTable

PLAYER = 'Actor/Pack/GameROMPlayer.sbactorpack'
AI = 'Actor/AIProgram/Player_Link.baiprog'
GUARD = 'Actor/AS/Player_GuardJust.bas'
ACTIONS = {
    'jump': {'PlayerJump': {'EnergyDashJump': 0.0, 'JumpHeight': 1.88, 'JumpHeightAddBySpeed': 5.0},
             'PlayerMove': {'EnergyDashTrig': 40.0}},
    'rush': {'PlayerSideStep': {'SpeedF': 0.2, 'FSpeedF': 0.2, 'JustAvoidTime': 6.0,
                                'Height': 1.0, 'FHeight': 1.0, 'UHeight': 0.6},
             'PlayerBackJump': {'JustAvoidTime': 6.0, 'BJHeight': 1.2}},
}

def raw(b):
    return bytes(oead.yaz0.decompress(b)) if b.startswith(b'Yaz0') else b

def member(archive, name):
    f = archive.get_file(name)
    if f is None:
        raise ValueError('缺少动作资源 ' + name)
    return bytes(f.data)

def set_float(obj, name, value):
    if name not in obj.params or obj.params[name].type() != oead.aamp.Parameter.Type.F32:
        raise ValueError('动作缺少浮点参数 ' + name)
    obj.params[name] = oead.aamp.Parameter(value)

def patch_ai(data, flags):
    doc = oead.aamp.ParameterIO.from_binary(data)
    nodes = doc.lists['Action'].lists.values()
    for flag in flags:
        for cls, params in ACTIONS.get(flag, {}).items():
            matches = [n for n in nodes if str(n.objects['Def'].params['ClassName'].v) == cls]
            if cls == 'PlayerJump' and len(matches) > 1:
                matches = [n for n in matches if str(n.objects['Def'].params['Name'].v) == 'ジャンプ']
            if len(matches) != 1:
                raise ValueError('无法唯一定位玩家动作 ' + cls)
            for k,v in params.items():
                set_float(matches[0].objects['SInst'], k, v)
    return bytes(doc.to_binary())

def patch_guard(data):
    doc = oead.aamp.ParameterIO.from_binary(data)
    event = doc.lists['Elements'].lists['Element1'].lists['Extend'].lists['HoldEvents'].objects['Event2']
    set_float(event, 'EndFrame', 12.0)
    return bytes(doc.to_binary())

def patch(title, table, output, flags):
    if not flags or set(flags) - {'jump','rush','parry'}:
        raise ValueError('无效动作选项')
    outer = oead.Sarc(title.read_bytes())
    old_player = member(outer, PLAYER)
    player = oead.Sarc(raw(old_player))
    writer = oead.SarcWriter.from_sarc(player)
    rst = ResourceSizeTable(raw(table.read_bytes()), False)
    def reserve(key, old, new):
        size = rst.get_size(key)
        if size and len(new) > len(old):
            rst.set_size(key, size + (len(new)-len(old))*10 + 8192)
    for key, enabled, change in [(AI, bool(set(flags) & ACTIONS.keys()), lambda b:patch_ai(b,flags)),
                                  (GUARD, 'parry' in flags, patch_guard)]:
        if enabled:
            original = member(player,key)
            result = change(original)
            reserve(key,original,result)
            writer.files[key] = result
    rebuilt = bytes(writer.write()[1])
    reserve(PLAYER.replace('.sbactorpack','.bactorpack'),raw(old_player),rebuilt)
    outer_writer = oead.SarcWriter.from_sarc(outer)
    outer_writer.files[PLAYER] = bytes(oead.yaz0.compress(rebuilt)) if old_player.startswith(b'Yaz0') else rebuilt
    (output/'TitleBG.pack').write_bytes(bytes(outer_writer.write()[1]))
    buf = io.BytesIO()
    rst.write(buf, False)
    (output/'ResourceSizeTable.product.srsizetable').write_bytes(bytes(oead.yaz0.compress(buf.getvalue())))

if __name__=='__main__':
    patch(*map(Path,sys.argv[1:4]),sys.argv[4:])

