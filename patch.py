"""Build a tutorial and perk override from the current MO2 record winners."""
from datetime import datetime
from hashlib import sha256
from io import BytesIO
import os
from pathlib import Path
import re
import struct
import sys
import zlib

ROOT = Path(__file__).resolve().parent
MO = ROOT.parents[1]
PROFILE = MO / "profiles" / os.environ["HELP_PROFILE"]
DATA = Path(os.environ["HELP_DATA"])
BUILD = ROOT / "build"
PLUGIN = "HorizonHelpCN.esp"
VERSION = "1.1.1"
MOD = "地平线帮助与教程修订-HorizonHelpCN"
DEST = MO / "mods" / MOD
OUT = BUILD / "package" / PLUGIN
MASTERS = ["Fallout4.esm", "Z_Architect.esm", "Z_Architect_WorldManager.esp", "Z_Horizon.esp"]
OUTPUT_MASTERS = MASTERS + ["pacify03.esp"]
GROUPS = (b"MISC", b"PERK", b"MESG")
# Chapter -> local form ID, HelpMenu local form ID, number of visible topics.
CHAPTERS = {
    1: (0x5271, 0x5272, 6), 2: (0x29FB, 0x29FD, 26),
    3: (0x2A4E, 0x2A4F, 2), 5: (0x2AA2, 0x2AA3, 11),
    6: (0x37E9, 0x37E8, 11), 7: (0x2D47, 0x2D46, 7),
    8: (0x2A48, 0x2A49, 4), 9: (0x2D48, 0x2D49, 3),
    10: (0x29FA, 0x29FC, 2),
}
BUTTONS = {
    2: {1: "熟练度总值与练习进度", 6: "爆烈熟练度（制作与拆除）",
        20: "武器熟练度 · 步枪/机枪", 21: "武器熟练度 · 手枪/霰弹枪",
        22: "武器熟练度 · 能量武器", 23: "潜伤熟练度",
        24: "武器熟练度 · 爆烈武器", 25: "武器熟练度 · 近战武器",
        26: "制作经验上限"},
    5: {2: "威尔逊 · 功能总览", 4: "威尔逊 · 修复、召唤与冷却",
        5: "威尔逊 · 充电与运费", 6: "威尔逊 · 装货与收货地点",
        7: "威尔逊 · 运送筛选", 8: "威尔逊 · 自动货运",
        9: "威尔逊 · 区域搜刮", 10: "威尔逊 · 搜刮筛选与工房工业",
        11: "威尔逊 · 远程管理、资源站与通知"},
}
MENUS = {CHAPTERS[ch][1]: ch for ch in BUTTONS}
# Local ID -> owner index, type, editor ID, text field, old fragment, replacement.
# The skill manager's MsgSkills indices determine the two notifications.
SKILL_TEXT = {
    0x06167D: (0, b"PERK", "PerkBobbleheadBigGuns", b"DESC",
               "获得+10”狙击武器“熟练度。", "潜伤熟练度 +10。"),
    0x1E2D95: (0, b"MESG", "Bobble_BigGuns_Msg", b"DESC",
               '获得+10"狙击武器"熟练度.', "潜伤熟练度 +10。"),
    0x124C55: (3, b"PERK", "Z_Focus_Sniper", b"DESC",
               "获得+30“狙击武器”熟练度.", "潜伤熟练度 +30。"),
    0x124C56: (3, b"MESG", "Z_Training_SpecConfirm_Sniper", b"DESC",
               '+30 "狙击武器"熟练度。', "潜伤熟练度 +30。"),
    0x122342: (3, b"MESG", "Z_Training_SpecSelection", b"ITXT",
               "神枪手 - 狙击武器", "神枪手 - 潜伤熟练度"),
    0x1251BE: (3, b"MESG", "Z_Training_SkillMenu2", b"DESC",
               "狙击武器...: ", "潜伤...: "),
    0x123F89: (3, b"MESG", "Z_EffectMsg_Skill_WeaponSniper", b"DESC",  # 17
               "你的”狙击武器“熟练度现在 %.1f", "手枪/霰弹枪熟练度提升至 %.1f"),
    0x1251BB: (3, b"MESG", "Z_EffectMsg_Skill_WeaponAssassination", b"DESC",  # 25
               "你的”狙击武器“熟练度现在 %.1f", "潜伤熟练度提升至 %.1f"),
}
# The sixteenth rank was added separately in both series.
RANKS = {}
for series, start, last in [("", 0x123F0D, 0x12461F), ("DISPLAY", 0x123F1C, 0x124620)]:
    for i, form in enumerate([*range(start, start + 15), last], 1):
        RANKS[form] = f"Z_Skill_WeaponSniper{series}{i:02d}"
TARGETS = {c[0]: (1, b"MISC") for c in CHAPTERS.values()} | {menu: (1, b"MESG") for menu in MENUS}
TARGETS.update({key: row[:2] for key, row in SKILL_TEXT.items()})
TARGETS.update({key: (3, b"PERK") for key in RANKS})
pack = struct.pack


def require(ok, message):
    if not ok:
        raise ValueError(message)


# Non-localized PERK overrides. The pinned non-DESC fields and source slots
# are the basis for the reference audit below, including VMAD fragments.
LEVELS = {}
for line in (ROOT / "升级页.tsv").read_text(encoding="utf8").splitlines():
    owner, hex_id, editor, title, translation, signature = line.split("\t")
    local = int(hex_id, 16)
    require(local not in TARGETS and translation, f"升级页重复编号或缺少译文 {editor}")
    TARGETS[local] = ([x.lower() for x in MASTERS].index(owner), b"PERK")
    LEVELS[local] = editor, title, translation, signature
require(len(LEVELS) == 278, "升级页记录不全")


def level_data(local, masters, parts):
    editor, title, text, signature = LEVELS[local]
    slots = [x.lower() for x in OUTPUT_MASTERS]
    raw = b"\0".join(x.encode() for x in masters)
    raw += b"".join(sub(k, v) for k, v in parts if k != b"DESC")
    require(sha256(raw).hexdigest() == signature, f"{editor} 来源或效果已变化，需重新核实引用和译文")
    require(sum(k == b"DESC" for k, v in parts) == 1, f"{editor} 描述字段异常")

    def relocate(value, offset):
        slot = value[offset + 3]
        return value[:offset + 3] + bytes([slots.index(masters[slot])]) + value[offset + 4:]

    # The signature above pins the source field order, excluding DESC.
    # Apply the four HorizonHelpCN_Tweaks edits after master relocation.
    data = bytearray()
    for index, (tag, value) in enumerate(parts):
        if tag == b"DESC":
            value = ztext(text)
        elif tag == b"FULL" and masters == ["fallout4.esm"]:
            # Localized training names are string IDs in the base game.
            require(editor.startswith("Training") and len(value) == 4, editor)
            value = ztext(title)
        elif masters != slots[:len(masters)]:
            # Outside Horizon's own slot layout the audited nonzero references
            # are next ranks, StrongBack03's spell and Pacify's global checks.
            if tag in (b"NNAM", b"SNAM") or (tag == b"DATA" and len(value) in (4, 6)):
                value = relocate(value, 0)
            elif tag == b"CTDA" and value[15]:
                require(struct.unpack_from("<H", value, 8)[0] == 74, editor)
                value = relocate(value, 12)
        if editor == "Gunslinger03" and index in (9, 10):
            # Remove the condition group excluding owners of Gunslinger04.
            require(tag == (b"PRKC" if index == 9 else b"CTDA"), editor)
            continue
        if editor == "Awareness" and tag == b"NNAM":
            continue  # Disconnect rank II without deleting its form.
        if editor == "AnimalFriend02" and index == 19:
            require(tag == b"CTDA" and value[12:16] == pack("<I", 0x1D2450), editor)
            rank4 = OUTPUT_MASTERS.index("Z_Horizon.esp") << 24 | 0x1249EB
            value = value[:12] + pack("<I", rank4) + value[16:]
        if editor == "IdiotSavant02" and index == 92:
            require(tag == b"CTDA" and value[0] == 0 and value[4:8] == pack("<f", 9), editor)
            value = b"\x60" + value[1:]  # INT >= 9
        data += sub(tag, value)
    return data


def pages():
    source = (ROOT / "教程.txt").read_text(encoding="utf-8-sig")
    result = {}
    for block in re.split(r"(?m)(?=^\[\d+\.\d+\] )", source.strip()):
        if not block:
            continue
        head, body = block.strip().split("\n", 1)
        key, title = head.split(" ", 1)
        key = key[1:-1]
        require(key not in result, f"重复页 {key}")
        body = re.sub(r"【([^】]+)】", r"<font color='#73FF94'><b>\1</b></font>", body)
        size = 17 if key in ("2.2", "2.4", "2.12", "2.14", "2.15", "5.2", "5.7", "5.10", "7.3", "7.5", "8.3") else 19
        text = f"<b><u>{title}</u></b>\n<font size='{size}'>{body}</font>"
        result[key] = text.replace("\n", "\r\n")
    expected = {f"{c}.{i}" for c, (_, _, n) in CHAPTERS.items() for i in range(1, n + 1)}
    require(set(result) == expected, f"目录不符 {expected ^ set(result)}")
    return result


def fields(blob):
    f = BytesIO(blob)
    while tag := f.read(4):
        length, = struct.unpack("<H", f.read(2))
        if tag == b"XXXX":
            length, = struct.unpack("<I", f.read(4))
            tag = f.read(6)[:4]
        data = f.read(length)
        require(len(data) == length, f"子记录截断 {tag}")
        yield tag, data


def sub(tag, data):
    return tag + pack("<H", len(data)) + data


def ztext(text):
    return text.encode("utf8") + b"\0"


def records(path):
    """Match the originating master as well as the local ID and record type."""
    with path.open("rb") as f:
        header = f.read(24)
        require(header[:4] == b"TES4", f"插件头无效 {path}")
        body = f.read(struct.unpack_from("<I", header, 4)[0])
        masters = [v[:-1].decode("utf8", errors="replace").lower()
                   for k, v in fields(body) if k == b"MAST"] + [path.name.lower()]
        while group := f.read(24):
            tag, size, kind = struct.unpack_from("<4sI4s", group)
            require(tag == b"GRUP" and size >= 24, f"非法记录组 {path} @{f.tell()-24}")
            end = f.tell() + size - 24
            if kind not in GROUPS:
                f.seek(end)
                continue
            while f.tell() < end:
                h = f.read(24)
                typ, length, flags, fid = struct.unpack_from("<4sIII", h)
                local = fid & 0xffffff
                target = TARGETS.get(local)
                if not target or target[1] != typ or masters[fid >> 24] != MASTERS[target[0]].lower():
                    f.seek(length, 1)
                    continue
                data = f.read(length)
                if flags & 0x40000:
                    data = zlib.decompress(data[4:])
                yield local, (path, masters, h, list(fields(data)))
            require(f.tell() == end, f"记录长度异常 {path}")


def profile_files():
    return {n: (PROFILE / (n + ".txt")).read_bytes()
            for n in ("modlist", "plugins", "loadorder")}


def lines(raw):
    return raw.decode("utf-8-sig").splitlines()


def resolve(profile):
    dirs = [MO / "overwrite"] + [MO / "mods" / s[1:] for s in lines(profile["modlist"])
                                  if s.startswith("+")] + [DATA]
    files = {}
    for folder in dirs:
        for filename in os.listdir(folder):
            if filename.lower().endswith((".esp", ".esm", ".esl")):
                files.setdefault(filename.lower(), folder / filename)
    enabled = [s[1:].lower() for s in lines(profile["plugins"]) if s.startswith("*")]
    order = [s.lower() for s in lines(profile["loadorder"]) if s and not s.startswith("#")]
    require([n for n in order if n in set(enabled)] == enabled, "plugins.txt 与 loadorder.txt 的启用项顺序不一致")
    return [files[n] for n in enabled]


def winners(active):
    result = {}
    for path in [DATA / "Fallout4.esm", *active]:
        if path.name.lower() != PLUGIN.lower():
            result.update(records(path))
    require(set(result) == set(TARGETS), f"缺少翻译记录 {set(TARGETS)-set(result)}")
    return result


def sized(value):
    return pack("<H", len(value)) + value


def vmad(raw, owner, chapter, texts):
    """Preserve all other properties. Only HelpMenu has a non-null form reference."""
    f = BytesIO(raw)
    def string():
        return f.read(struct.unpack("<H", f.read(2))[0])
    header = f.read(6)
    require(header == pack("<3H", 6, 2, 1) and string() == b"Script_Z_MailHelpEntry",
            f"第 {chapter} 章绑定变化")
    status = f.read(3)
    count = struct.unpack_from("<H", status, 1)[0]
    dst = bytearray(raw[:f.tell()])
    names = set()
    _, menu, last = CHAPTERS[chapter]
    for _ in range(count):
        start = f.tell()
        name = string().decode()
        names.add(name)
        kind, _ = f.read(2)
        dst += raw[start:f.tell()]
        if (name, kind) == ("Enabled", 5):
            dst += f.read(1)
        elif (name, kind) == ("HelpMenu", 1):
            dst += f.read(4)
            old, = struct.unpack("<I", f.read(4))
            require(old == owner << 24 | menu, f"{chapter} 菜单指向异常 {old:08X}")
            dst += pack("<I", 0x01000000 | menu)
        elif name in ("HelpSubMenus", "HelpMessage") and kind in (11, 12):
            n, = struct.unpack("<I", f.read(4))
            if name == "HelpSubMenus" and kind == 11:
                # DocumentationMenuSub indexes both arrays using the selected button.
                slots = max(n, last + 1) if chapter in BUTTONS else n
                dst += pack("<I", slots)
                for _ in range(n):
                    ref = f.read(8)
                    require(ref[4:] == bytes(4), f"{chapter} 章出现非空子菜单")
                    dst += ref
                dst += pack("<HHI", 0, 0xffff, 0) * (slots - n)
            elif name == "HelpMessage" and kind == 12:
                original = [string() for _ in range(n)]
                if chapter == 2:
                    require(n in (25, 26, last + 1), "熟练度目录结构已改变")
                    tail = []
                elif chapter == 5:
                    # Keep the unused work-site text after the last visible topic.
                    require(n in (5, last + 2), "实用工具目录结构已改变")
                    tail = original[-1:]
                else:
                    require(n > last, f"{chapter} 章数组过短")
                    tail = original[last + 1:]
                messages = original[:1] + [texts[f"{chapter}.{i}"].encode("utf8")
                                            for i in range(1, last + 1)] + tail
                dst += pack("<I", len(messages))
                for value in messages:
                    dst += sized(value)
            else:
                raise ValueError(f"属性类型异常 {name} {kind}")
        else:
            raise ValueError(f"未知帮助属性 {name} {kind}")
    require(names == {"Enabled", "HelpMenu", "HelpSubMenus", "HelpMessage"} and not f.read(),
            f"第 {chapter} 章属性结构变化")
    return bytes(dst)


def skill_data(local, parts):
    fields_by_tag = dict(parts)
    if local in RANKS:
        editor = RANKS[local]
        tag, old, new = b"FULL", '"狙击武器"熟练度', '"潜伤"熟练度'
    else:
        _, _, editor, tag, old, new = SKILL_TEXT[local]
    require(fields_by_tag[b"EDID"] == ztext(editor), f"记录标识变化 {local:06X} {editor}")
    old, new = old.encode(), new.encode()
    require(sum(v.count(old) for t, v in parts if t == tag) == 1, f"原文变化 {editor} {tag}")
    data = bytearray()
    for t, v in parts:
        if t == tag:
            v = v.replace(old, new)
        elif local in RANKS and t == b"DESC":
            if "DISPLAY" in editor:
                # Entry point 18 adds a flat amount to the sneak attack multiplier.
                require(fields_by_tag[b"DATA"] == bytes((18, 2, 3)), f"潜伤效果变化 {editor}")
                bonus, = struct.unpack("<f", fields_by_tag[b"EPFD"])
                v = ztext(f"潜行攻击的伤害倍率 +{bonus:.2f}。")
            else:
                v = ztext("你的潜伤熟练度提高了，生存之旅也更顺畅了。")
        data += sub(t, v)
    return data


def override(local, record, texts):
    path, masters, header, parts = record
    require(masters[0] == "fallout4.esm", f"主文件发生变化 {path}")
    owner = TARGETS[local][0]
    if local in LEVELS:
        data = level_data(local, masters, parts)
    elif owner == 1:
        data = help_data(local, masters, parts, texts)
    else:
        # Keep all CTDA, QNAM, and other embedded references in their original slots.
        require(masters == [m.lower() for m in MASTERS],
                f"熟练度记录需要重新映射主文件 {path} {local:06X}")
        data = skill_data(local, parts)
    flags, = struct.unpack_from("<I", header, 8)
    require(not flags & 0x20, f"翻译记录被删除 {local:06X}")
    return pack("<4sIII", header[:4], len(data), flags & ~0x40000, owner << 24 | local) + header[16:] + data


def help_data(local, masters, parts, texts):
    owner = masters.index("z_architect.esm")
    buttons = 0
    data = bytearray()
    if local in MENUS:
        chapter = MENUS[local]
        fields_before_buttons = [b"EDID", b"DESC", b"FULL", b"INAM", b"DNAM", b"NNAM"]
        slots = CHAPTERS[chapter][2] + 1
        current = len(parts) - len(fields_before_buttons)
        require(current in ((25, 26, slots) if chapter == 2 else (4, slots)),
                f"第 {chapter} 章按钮数量变化 {current}")
        expected = fields_before_buttons + [b"ITXT"] * slots
        # Existing labels only change at positions explicitly covered by BUTTONS.
        parts = parts + [(b"ITXT", b"")] * (slots - current)
    else:
        chapter = next(c for c, row in CHAPTERS.items() if row[0] == local)
        expected = [b"EDID", b"VMAD", b"OBND", b"PTRN", b"FULL", b"MODL", b"MODT", b"DATA"]
    require([t for t, _ in parts] == expected, f"{local:06X} 字段结构变化，请核对外部引用")
    for tag, value in parts:
        if tag == b"VMAD":
            value = vmad(value, owner, chapter, texts)
        elif tag == b"ITXT":
            if buttons in BUTTONS[chapter]:
                value = ztext(BUTTONS[chapter][buttons])
            buttons += 1
        elif tag in (b"INAM", b"PTRN"):
            require(len(value) == 4 and value[3] == 0, f"{tag} 引用需要重映射")
        data += sub(tag, value)
    return data


def build():
    texts = pages()
    profile = profile_files()
    current = winners(resolve(profile))
    header = sub(b"HEDR", pack("<fII", 1.0, len(TARGETS) + len(GROUPS), 0x800))
    header += sub(b"CNAM", ztext("HorizonHelpCN"))
    header += sub(b"SNAM", ztext(f"地平线帮助与教程修订 {VERSION} | 生存大修 v1.57"))
    for name in OUTPUT_MASTERS:
        header += sub(b"MAST", ztext(name)) + sub(b"DATA", bytes(8))
    plugin = pack("<4sIIIII", b"TES4", len(header), 0x200, 0, 0, 131) + header
    for kind in GROUPS:
        group = b""
        for local in sorted(current):
            if TARGETS[local][1] == kind:
                print(f"{local:06X} {current[local][0].name}")
                group += override(local, current[local], texts)
        plugin += pack("<4sI4s12x", b"GRUP", len(group)+24, kind) + group
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_bytes(plugin)
    (BUILD / "profile.sha256").write_text(profile_hash(profile))
    print(f"{OUT.name} / {len(texts)} 页 / {len(plugin)} 字节 / SHA256 {sha256(plugin).hexdigest()}")


def profile_hash(profile):
    return sha256(b"\0".join(profile.values())).hexdigest()


def profile_updates(profile):
    changes = {}
    for name, entry in [("modlist", "+" + MOD), ("loadorder", PLUGIN), ("plugins", "*" + PLUGIN)]:
        raw = profile[name]
        rows = raw.splitlines(keepends=True)
        key = entry.lstrip("+-*").lower()
        matches = [i for i, row in enumerate(lines(raw)) if row.lstrip("+-*").lower() == key]
        require(len(matches) <= 1, f"{name} 中出现重复项 {entry}")
        if matches:
            # MO2's left pane controls file priority, not plugin load order.
            # Keep the enabled mod in place when it actually supplies this ESP.
            if lines(raw)[matches[0]] == entry:
                continue
            rows.pop(matches[0])
        nl = b"\r\n" if b"\r\n" in raw else b"\n"
        if name == "modlist":
            rows.insert(1, entry.encode("utf8") + nl)
        else:
            if not rows[-1].endswith(b"\n"):
                rows[-1] += nl
            rows.append(entry.encode("utf8") + nl)
        changes[name] = b"".join(rows)
    return changes


def check_priority(active, target):
    require(active.count(target) == 1, "当前启用的补丁来源不符")
    index = active.index(target)
    before = {x.name.lower() for x in active[:index]}
    require(all(x.lower() in before for x in OUTPUT_MASTERS[1:]), "缺少前置插件或加载顺序不正确")
    for path in active[index + 1:]:
        for local, _ in records(path):
            raise ValueError(f"{path.name} 在补丁之后覆盖了 {local:06X}")


def install(update_only=False):
    profile = profile_files()
    require(profile_hash(profile) == (BUILD / "profile.sha256").read_text(),
            "构建后配置已变化，请按最新文件重新生成")
    data = OUT.read_bytes()
    parsed = dict(records(OUT))
    require(set(parsed) == set(TARGETS), "产物中的翻译记录不全")
    texts = pages()
    sources = winners(resolve(profile))
    for local, rec in parsed.items():
        require(rec[1][:-1] == [m.lower() for m in OUTPUT_MASTERS], "主文件列表不符")
        require(override(local, sources[local], texts) == rec[2] + b"".join(sub(t,v) for t,v in rec[3]),
                f"生成内容与翻译不一致 {local:06X}")
    require(not (MO / "overwrite" / PLUGIN).exists(), "overwrite 中存在同名插件")
    target = DEST / PLUGIN
    meta = DEST / "meta.ini"
    changes = profile_updates(profile)
    if update_only:
        require(not changes, f"需要修改 {', '.join(changes)}，请退出 MO2 后再安装")
        require(target.is_file() and meta.is_file(), "首次安装请先退出 MO2")
    if target.exists():
        check_priority(resolve({**profile, **changes}), target)
        require(b"HorizonHelpCN" in target.read_bytes()[:200], "同名插件并非本项目")
    if update_only:
        print("MO2 正在运行，仅更新已启用的 ESP 和版本号")
    backup = BUILD / "backup" / datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    backup.mkdir(parents=True)
    for name, raw in profile.items():
        (backup / (name + ".txt")).write_bytes(raw)
    if target.exists():
        (backup / PLUGIN).write_bytes(target.read_bytes())
    print("配置备份", backup)
    DEST.mkdir(exist_ok=True)
    staged = backup / (PLUGIN + ".new")
    staged.write_bytes(data)
    staged.replace(target)
    if meta.exists():
        original = meta.read_bytes()
        (backup / "meta.ini").write_bytes(original)
        meta.write_bytes(re.sub(rb"(?m)^version=[^\r\n]*", b"version=" + VERSION.encode(), original, count=1))
    else:
        meta.write_text(f"[General]\nmodid=0\nversion={VERSION}\ngameName=Fallout4\n", encoding="utf8")
    for name, raw in changes.items():
        path = PROFILE / (name + ".txt")
        tmp = path.with_suffix(".HorizonHelpCN.tmp")
        tmp.write_bytes(raw)
        tmp.replace(path)
    installed = profile_files()
    require(installed == {**profile, **changes}, "安装期间 MO2 配置发生变化，请核对当前配置")
    active = resolve(installed)
    check_priority(active, target)
    require(target.read_bytes() == data, "安装文件与构建产物不符")
    counts = " + ".join(f"{sum(t == kind for _, t in TARGETS.values())} {kind.decode()}" for kind in GROUPS)
    print(f"安装完成 {target} / {len(active)} 个星标插件 / 最后覆盖 {counts}")


if __name__ == "__main__":
    {"build": build, "install": install, "update-only": lambda: install(update_only=True)}[sys.argv[1]]()
