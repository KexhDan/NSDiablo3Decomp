#!/usr/bin/env python3
"""Generate ignored 2.6.2 C++ bindings and includes from a local extracted game.

  python3 tools/bootstrap_game_data.py GAME_DIR                 # 2.6.2: everything, from the .nss
  python3 tools/bootstrap_game_data.py --raw-tables 2.7.7       # later version: RAW_TABLES only
  python3 tools/bootstrap_game_data.py --raw-tables 2.7.7 --check
  python3 tools/bootstrap_game_data.py --only 2.7.7 [GAME_2_7_7_DIR]   # no 2.6.2 dump at all
  python3 tools/bootstrap_game_data.py --no-switch PS4_METADATA_DIR --protoc /path/to/protoc-2.6.0

For a later version (--version, default tools/config.toml) the 2.6.2 includes are generated and
verified first; the version then replaces the includes it changed (RAW_TABLES, lua_tables.inc,
error_sounds.inc, nvn_entry_points.inc, sno_calls.inc, gbid_rows.inc). Each replacement is
verified against manifest["versions"][version].
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import struct
import subprocess
from tempfile import TemporaryDirectory

from game_button_maps import generate_buttons
from game_lua_tables import LuaTableImage, generate_lua_tables
from game_proto import schema
from game_protoc import NAME as PROTOC_NAME, build_protoc
from game_sno_tables import generate
from project_version import VERSION
from validation.elf import Elf
from data import relative_relocs
from verify_original_inputs import InputError, require_inputs

ROOT = Path(__file__).resolve().parents[1]
BINDINGS = ROOT / "src/X/Common/Protobuf"
INCLUDES = ROOT / "src/X/Common/generated-game-data"
PROTO_INCLUDE = "../../../Contrib/Contrib/BlizzardProtoBuf/2.6.0/src/src/"


def digest(data):
    return hashlib.sha256(data).hexdigest()


SOURCE_DIR_2_6_2 = "D:/BuildServer/2/work/code/branches/2_6_2/X/Common/Protobuf/"


def adapt(path, text, source_dir=SOURCE_DIR_2_6_2, layout_checks=True):
    """Apply the checked Hydra ABI, original diagnostic lines and project layout checks.

    source_dir is the build-server directory the #line directive names; layout_checks
    appends layout/<Name>.inc (2.6.2 DWARF sizes) to the header."""
    text = re.sub(r'#include <(google/protobuf/[^>]+)>', rf'#include "{PROTO_INCLUDE}\1"', text)
    text = re.sub(r'(?:::)?std::(pair|string)\b', r'::blz::\1', text)
    if path.suffix == ".h":
        text = text.replace("#include <string>\n\n", "").replace("#include <string>\n", "")
        text = text.replace(f'#include "{PROTO_INCLUDE}google/protobuf/extension_set.h"\n', '')
        enum_marker = r'^template <> struct is_proto_enum<[^\n]*\n'
        text = re.sub(enum_marker, lambda _: (
            "// protoc also emits an is_proto_enum<> specialisation before each GetEnumDescriptor<>; they are\n"
            "// left out here with template_util.h (see generated_enum_reflection.h). Nothing compiled uses them.\n"
        ), text, count=1, flags=re.M)
        text = re.sub(enum_marker, "", text, flags=re.M)
        # Retain two editorial differences in the previously reviewed sources.
        if path.name == "Hero.pb.h":
            marker = "// @@protoc_insertion_point(field_set_allocated:D3.Hero.Digest.original_hero_id)\n}"
            text = text.replace(marker, marker + "\n")
        if not layout_checks:
            return text
        checks = (BINDINGS / "layout" / (path.name.split(".")[0] + ".inc")).read_text()
        end = text.rindex("#endif")
        return text[:end] + "\n" + checks + "\n" + text[end:]

    lines = text.splitlines(keepends=True)
    lines[2] = f'#line 4 "{source_dir}{path.name}"\n'
    name = path.name.split(".")[0]
    check = next(i for i, line in enumerate(lines, 1) if "GOOGLE_CHECK(file != NULL)" in line) + 5
    if name == "Console":
        check = 65  # Line cited by the reviewed source comment.
    if name == "PartyMessage":
        extra = ["// Hydra protoc's five extra lines; the static initializer shows these game headers.",
                 '#include "../../../Contrib/Contrib/blz/include/blz/tuple.h"',
                 '#include "../SNO/SNOName.h"', '#include "../WorldPlace.h"', '#include "../../Client/Gfx/GfxVB.h"']
    else:
        extra = ["// The Hydra protoc that generated the original emits five more lines in this include block",
                 "// than stock protoc 2.6.0; what they held is not recoverable. These five comment lines stand",
                 "// in for them so every GOOGLE_CHECK below keeps the __LINE__ the binary has (the",
                 f"// `file != NULL` check in protobuf_AssignDesc_{name}_2eproto is at line {check}, for one).", "//"]
    lines[8:8] = [line + "\n" for line in extra]
    text = "".join(lines)
    internal = "::google::protobuf::internal::"
    ident = name + "_2eproto"
    startup = "StaticDescriptorInitializer_Struct_" + ident
    text = text.replace("  GOOGLE_PROTOBUF_VERIFY_VERSION;", (
        f"\n  GOOGLE_CHECK({internal}IsStartupProtobufLibraryStarted());\n"
        f"  GOOGLE_CHECK(!{internal}IsStartupProtobufLibraryComplete());\n\n"
        "  GOOGLE_PROTOBUF_VERIFY_VERSION;"
    ))
    text = text.replace("// Force AddDescriptors() to be called at static initialization time.",
                        f"{internal}ProtobufStartupStruct {startup};")
    text = text.replace(f"    protobuf_AddDesc_{ident}();",
                        f"    {internal}OnStartup(&{startup},\n"
                        f"                                            &protobuf_AddDesc_{ident});")
    instance = f"static_descriptor_initializer_{ident}_;"
    text = text.replace("} " + instance, f"}};\nStaticDescriptorInitializer_{ident} " + instance)

    # Hydra validates on input and omits the stock serialization diagnostic.
    def utf8_check(match):
        indent, args, phase = match.groups()
        if phase == "SERIALIZE":
            return ""
        return f"{indent}DO_({internal}IsStructurallyValidUTF8(\n{args}));\n"

    return re.sub(r"^( *)::google::protobuf::internal::WireFormat::VerifyUTF8StringNamedField\(\n"
                  r"((?:[^\n]+\n)?[^\n]+),\n *::google::protobuf::internal::WireFormat::(PARSE|SERIALIZE),\n"
                  r' *"[^"]+"\);\n', utf8_check, text, flags=re.M)


def binding_paths(manifest):
    for name, row in manifest.items():
        for ext in ("cc", "h"):
            yield BINDINGS / f"{name}.pb.{ext}", row[ext + "_sha256"]


# nvn::nvnLoadCPPProcs in data/<version>/main.elf: (start, end, number of procedures). Each
# procedure is loaded as `adrp x1, name; add x1, x1, :lo12:name; ...; blr x19`, in header order.
NVN_LOADERS = {
    "2.7.7": (0xe25f0, 0xe5e7c, 516),
}


def nvn_loader_names(image, version):
    """Procedure names in the order nvnLoadCPPProcs loads them, from its x1 operands."""
    start, end, count = NVN_LOADERS[version]
    code = image.read_vaddr(start, end - start)
    if len(code) != end - start:
        raise ValueError(f"{version} NVN loader at {start:#x} is outside the image")
    names, page = [], None
    for pc in range(start, end, 4):
        insn = struct.unpack_from("<I", code, pc - start)[0]
        if insn & 0x9f00001f == 0x90000001:  # adrp x1
            imm = ((insn >> 5) & 0x7ffff) << 2 | (insn >> 29) & 3
            page = (pc & ~0xfff) + ((imm - (1 << 21) if imm & (1 << 20) else imm) << 12)
        elif insn & 0xffc003ff == 0x91000021 and page is not None:  # add x1, x1, #imm12
            address = page + ((insn >> 10) & 0xfff)
            raw = image.read_vaddr(address, 256)
            names.append(raw[:raw.index(0)])
            page = None
    if len(names) != count:
        raise ValueError(f"{version} NVN loader names {len(names)} procedures, expected {count}")
    return names


def nvn_entry_points(image, version="2.6.2"):
    if version == "2.6.2":
        # The loader's 498 NUL-terminated procedure names are consecutive in .rodata.
        names = image.read_vaddr(0xd6bfe7, 15002).split(b"\0")
        if len(names) != 499 or names[-1]:
            raise ValueError("unexpected NVN procedure-name table")
        names = names[:-1]
    else:
        names = nvn_loader_names(image, version)
    if any(not re.fullmatch(rb"nvn[A-Z][A-Za-z0-9]*", name) for name in names):
        raise ValueError("unexpected NVN procedure-name table")
    return "".join(f"NVN_ENTRY({name[3:].decode('ascii')})\n" for name in names)


# Tables 2.6.2 reads from the .nss by symbol. For 2.7.7 the addresses are the operands of the
# code that uses each table in data/2.7.7/main.elf (or its data symbol):
#   events     the 135 {category, event, label, operand} rows (EventGetByID is inlined; the run of
#              135 24-byte rows with a relocated label is unique in .data)
#   palette    FontGetColorForFontSpecifier (0x710066c000: adrp/add)
#   hotbar     PlayerSetHotbarBtnAssignment (0x7100520b60: adrp/add of sGetAnchorName's table)
#   mirror     MirrorImageBrainActionUpdate (0x71008556b0: adrp/add)
#   sounds     UIGame::DisplayError (0x71003d65e0: adrp/add, then ldr w by GameError; 196 in 2.7.7)
#   issuer     _ZL23BD_DEFAULT_ISS_ENV_JSON in data/2.7.7/data_symbols.csv
GAMEPLAY = {
    "2.6.2": {"events": (0x103b4e0, 135), "palette": 0xe538a0, "hotbar": 0x104ad30,
              "mirror": 0x1097e08, "sounds": (0xe4495c, 185), "issuer": (0xe3ca60, 406)},
    "2.7.7": {"events": (0x10a0b68, 135), "palette": 0xec8fa0, "hotbar": 0x10aeb80,
              "mirror": 0x10fce68, "sounds": (0xebb7f0, 196), "issuer": (0xeb2d5c, 406)},
}


def gameplay_tables(image, relocations, version="2.6.2"):
    where = GAMEPLAY[version]

    def string_at_pointer(slot):
        address = relocations[slot]
        raw = image.read_vaddr(address, 1024)
        return json.dumps(raw[:raw.index(0)].decode("ascii"))

    events = []
    start, count = where["events"]
    for slot in range(start, start + count * 24, 24):
        category, event, operand = struct.unpack("<ii8xi4x", image.read_vaddr(slot, 24))
        label = string_at_pointer(slot + 8)
        events.append(f"    {{ {category}, {event}, {label}, {operand} }},\n")

    palette = image.read_vaddr(where["palette"], 40 * 4)
    return {
        "achievement_events.inc": "".join(events),
        "font_colors.inc": "".join(
            "    RGBAColor(" + ", ".join(f"0x{value:02x}" for value in rgba) + "),\n"
            for rgba in struct.iter_unpack("4B", palette)
        ),
        "hotbar_anchors.inc": "".join(
            f"    case {2 + i}: return {string_at_pointer(where['hotbar'] + 8 * i)};\n" for i in range(4)
        ),
        "mirror_attacks.inc": "".join(
            f"        {string_at_pointer(where['mirror'] + 8 * i)},\n" for i in range(3)
        ),
    }


def error_sounds(image, version="2.6.2"):
    address, count = GAMEPLAY[version]["sounds"]
    sounds = struct.unpack(f"<{count}I", image.read_vaddr(address, count * 4))
    return "\n".join(
        "    " + ", ".join(map(str, sounds[i:i + 10])) + "," for i in range(0, len(sounds), 10)
    ) + "\n"


def issuer_mapping(image, version="2.6.2"):
    address, size = GAMEPLAY[version]["issuer"]
    issuer_data = image.read_vaddr(address, size)
    if not issuer_data.endswith(b"\0"):
        raise ValueError("unterminated Switch issuer mapping")
    return json.dumps(issuer_data[:-1].decode("ascii")) + "\n"


# Fixed-size tables copied row by row from the image: (include name, address, rows, row layout).
# 2.6.2 reads them from the .nss. 2.7.7 ships no .nss; its addresses are the operands of the code
# that uses each table in data/2.7.7/main.elf:
#   account_attribs / account_wide_attribs / partition_attribs: AccountDefinition_SerializeAttributes
#     (0x71006b38fc / 0x71006b391c / 0x71006b390c, counts 23 / 10 / 13 in w1)
#   hero_attribs: HeroDefinitionSavedAttributeGetInt (0x71006e32ac, count 27)
#   actor_particles: RActorsInitializeForGame (0x71002fc464, loop bound 0x33)
RAW_TABLES = {
    "2.6.2": (
        ("account_attribs", 0xe53ed4, 21, "<ii"),
        ("account_wide_attribs", 0xe53f7c, 10, "<ii"),
        ("partition_attribs", 0xe53fcc, 11, "<ii"),
        ("hero_attribs", 0xe54c10, 27, "<ii"),
        ("actor_particles", 0xe42d58, 51, "<iiiI"),
    ),
    "2.7.7": (
        ("account_attribs", 0xec9aa4, 23, "<ii"),
        ("account_wide_attribs", 0xec9b5c, 10, "<ii"),
        ("partition_attribs", 0xec9bac, 13, "<ii"),
        ("hero_attribs", 0xeca830, 27, "<ii"),
        ("actor_particles", 0xeb99fc, 51, "<iiiI"),
    ),
}


def raw_tables(image, version="2.6.2"):
    """{include name: text} for the RAW_TABLES of a version, read through image.read_vaddr."""
    tables = {}
    for name, address, count, layout in RAW_TABLES[version]:
        size = count * struct.calcsize(layout)
        raw = image.read_vaddr(address, size)
        if len(raw) != size:
            raise ValueError(f"{name}: {version} table at {address:#x} is outside the image")
        tables[name + ".inc"] = "".join(
            "    { " + ", ".join(map(str, row)) + " },\n" for row in struct.iter_unpack(layout, raw)
        )
    return tables


def write_raw_tables(version, check=False):
    """Write (or with check, compare) RAW_TABLES[version] from data/<version>/main.elf."""
    image = Elf(ROOT / "data" / version / "main.elf")
    stale = []
    for name, text in raw_tables(image, version).items():
        path = INCLUDES / name
        if path.is_file() and path.read_text() == text:
            continue
        stale.append(name)
        if not check:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)
    verb = "differ" if check else "written"
    print(f"{version}: {len(RAW_TABLES[version])} tables, {len(stale)} {verb}: {', '.join(stale) or '-'}")
    return 1 if check and stale else 0


def version_sno_tables(template, version):
    """sno_calls.inc and gbid_rows.inc for a version that ships no .nss (tools/game_sno_calls.py).

    template is the 2.6.2 sno_calls.inc text (its sLookupSNO lines are reused where the call is
    unchanged); the calls and the GBID table are decoded from data/<version>/main.elf and named
    with the enumerators the current headers give those values."""
    import game_sno_calls as calls
    import global_sno_map as gsm

    header = gsm.HEADER.read_text()
    sno_names = calls.enum_names(header, r"GLOBALSNO_(?!FLAG_)\w+")
    gbid_names = calls.enum_names(header, r"GLOBALGBID_\w+")
    groups = calls.enum_names((ROOT / "src/X/Common/SNO/SNOFiles.h").read_text(), r"(?!SNOENTRY_)[A-Z0-9_]+_SNO")
    old_lines = [line for line in template.split("\n") if "sLookupSNO(" in line]
    text, _, _ = calls.sno_calls(calls.extras_normalized(gsm.lookup_calls("2.6.2")), old_lines,
                                 calls.extras_normalized(gsm.lookup_calls(version)), sno_names, groups)
    return {"sno_calls.inc": text, "gbid_rows.inc": calls.gbid_rows(gsm.gbid_rows(version), gbid_names)}


def version_tables(image, version, sno_template=None):
    """The includes a later version replaces, from data/<version>/main.elf: the Lua, error sound and raw tables,
    plus sno_calls.inc / gbid_rows.inc when the 2.6.2 sno_calls.inc text is given as sno_template.

    Returns ({include name: text}, Lua evidence JSON)."""
    tables = raw_tables(image, version)
    # GameError gained entries throughout the table, so the old indices no longer apply.
    tables["error_sounds.inc"] = error_sounds(image, version)
    tables["lua_tables.inc"], evidence = generate_lua_tables(LuaTableImage(ROOT, image, version))
    if version in NVN_LOADERS:
        tables["nvn_entry_points.inc"] = nvn_entry_points(image, version)
    if sno_template is not None:
        tables.update(version_sno_tables(sno_template, version))
    return tables, evidence


def expected_includes(manifest, version):
    """{include name: sha256} a checkout of version should hold: the 2.6.2 pins, with the includes
    that version replaces taken from manifest["versions"][version]."""
    pins = dict(manifest["includes"])
    if version != "2.6.2":
        pins.update(manifest["versions"][version]["includes"])
    return pins


def check_inventory(tables, expected, label):
    """Refuse a version whose generated includes differ from its manifest entry; name the digests
    of the includes the manifest does not pin yet so they can be reviewed and added."""
    if tables.keys() == expected["includes"].keys():
        return
    unpinned = sorted(tables.keys() - expected["includes"].keys())
    absent = sorted(expected["includes"].keys() - tables.keys())
    detail = "; ".join([f"not pinned: {name} {digest(tables[name].encode())}" for name in unpinned]
                       + [f"pinned but not generated: {name}" for name in absent])
    raise ValueError(f"{label} include inventory differs from manifest ({detail})")


def verify(tables, evidence, expected, label):
    if digest(evidence.encode()) != expected["lua_evidence_sha256"]:
        raise ValueError(f"{label} SWIG evidence differs from its reviewed hash")
    for name, text in tables.items():
        if digest(text.encode()) != expected["includes"][name]:
            raise ValueError(f"{label} table reconstruction mismatch: {name} (check llvm-objdump version)")


def bootstrap(args):
    game = args.game.resolve()
    require_inputs(game, nso=args.nso)
    nss = game / "romfs/DiabloIIINX64r.nss"
    image = Elf(nss)
    manifest = json.loads((ROOT / "config/local_game_data.json").read_text())
    descriptors = manifest["descriptors"]
    raw_schemas = {}
    for name, row in descriptors.items():
        raw = image.read_vaddr(int(row["address"], 16), row["length"])
        if digest(raw) != row["sha256"]:
            raise ValueError(f"descriptor mismatch: {name}")
        raw_schemas[name] = schema(raw)

    # A checkout that targets a later version has GlobalSNO.h renumbered for it
    # (tools/global_sno_map.py --apply); the 2.6.2 calls are named through the inverse mapping.
    names = None
    if VERSION != "2.6.2":
        import global_sno_map as gsm
        names = gsm.old_names("2.6.2", VERSION, gsm.HEADER.read_text())
    tables = generate(ROOT, image, nss, args.objdump, names)
    tables["button_maps.inc"] = generate_buttons(image, nss, args.objdump)
    lua_image = LuaTableImage(ROOT, image)
    tables["nvn_entry_points.inc"] = nvn_entry_points(image)
    tables.update(gameplay_tables(image, lua_image.relocations))
    tables["lua_tables.inc"], evidence = generate_lua_tables(lua_image)
    tables["error_sounds.inc"] = error_sounds(image)
    tables["issuer_mapping.inc"] = issuer_mapping(image)

    tables.update(raw_tables(image, "2.6.2"))

    if tables.keys() != manifest["includes"].keys():
        raise ValueError("generated include inventory differs from manifest")
    verify(tables, evidence, manifest, "2.6.2")

    # The .nss proves the 2.6.2 inputs; a checkout that targets a later version then takes the
    # tables that version changed from its own image (config.toml default_version).
    version = args.version or VERSION
    if version != "2.6.2":
        expected = manifest["versions"][version]
        later, evidence = version_tables(Elf(ROOT / "data" / version / "main.elf"), version,
                                         sno_template=tables["sno_calls.inc"])
        check_inventory(later, expected, version)
        verify(later, evidence, expected, version)
        tables.update(later)

    build = ROOT / "build"
    build.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=build, prefix="game-data-") as tmp:
        stage = Path(tmp)
        missing = [(p, sha) for p, sha in binding_paths(descriptors)
                   if not p.is_file() or digest(p.read_bytes()) != sha]
        outputs = {INCLUDES / name: text.encode() for name, text in tables.items()}
        outputs[build / "try/lua_wrapper_evidence/tables.evidence.json"] = evidence.encode()
        if missing and not args.bindings_from:
            compiler = args.protoc or "protoc"
            if args.build_protoc or args.protoc_archive:
                compiler = build_protoc(build, args.protoc_archive)
            elif not args.protoc and (build / "game-tools" / PROTOC_NAME).exists():
                compiler = str(build / "game-tools" / PROTOC_NAME)
            version = subprocess.check_output([compiler, "--version"], text=True).strip()
            if version != "libprotoc 2.6.0":
                raise ValueError(f"expected libprotoc 2.6.0, found {version}. Pass --build-protoc or --protoc /path/to/protoc-2.6.0")
            for name, proto in raw_schemas.items():
                (stage / (name + ".proto")).write_text(proto)
            subprocess.run([compiler, "-I.", "--cpp_out=.", *[n + ".proto" for n in raw_schemas]],
                           cwd=stage, check=True)
        if missing:
            for path, expected in binding_paths(descriptors):
                if args.bindings_from:
                    content = (args.bindings_from / path.name).read_bytes()
                else:
                    content = adapt(path, (stage / path.name).read_text()).encode()
                if digest(content) != expected:
                    raise ValueError(f"{path.name} differs from its reviewed source; no files installed")
                outputs[path] = content
        for path, content in outputs.items():
            if path.is_file() and path.read_bytes() == content:
                continue
            path.parent.mkdir(parents=True, exist_ok=True)
            scratch = stage / (path.name + ".ready")
            scratch.write_bytes(content)
            scratch.replace(path)
    print(f"Ready: {len(descriptors)} verified binding pairs and {len(tables)} local data includes.")


def bootstrap_version_only(version, game=None):
    """Every local data include from data/<version>/main.elf alone, with no 2.6.2 dump.

    Includes the manifest pins for the version are checked against those pins; the rest
    (2.6.2 pins them only from the .nss) cannot be, and are reported as unverified.
    The protobuf bindings are written separately by tools/bootstrap_protobuf.py."""
    import game_button_maps
    import game_sno_calls as calls
    import global_sno_map as gsm

    elf_path = ROOT / "data" / version / "main.elf"
    if not elf_path.is_file():
        if game is None:
            raise ValueError(f"{elf_path} is missing: pass the {version} game folder (exefs/main) to convert it")
        import nso2elf
        elf_path.write_bytes(nso2elf.convert((game / "exefs/main").read_bytes()))
        print(f"Wrote {elf_path.relative_to(ROOT)} from {game / 'exefs/main'}")
    image = Elf(elf_path)
    manifest = json.loads((ROOT / "config/local_game_data.json").read_text())

    tables, evidence = version_tables(image, version)
    header = gsm.HEADER.read_text()
    sno_names = calls.enum_names(header, r"GLOBALSNO_(?!FLAG_)\w+")
    gbid_names = calls.enum_names(header, r"GLOBALGBID_\w+")
    groups = calls.enum_names((ROOT / "src/X/Common/SNO/SNOFiles.h").read_text(), r"(?!SNOENTRY_)[A-Z0-9_]+_SNO")
    tables["sno_calls.inc"] = calls.sno_calls_fresh(calls.extras_normalized(gsm.lookup_calls(version)),
                                                    sno_names, groups, calls.pointer_variables(version),
                                                    calls.effect_variables((ROOT / "src/X/Common/GlobalSNO.cpp").read_text()))
    tables["gbid_rows.inc"] = calls.gbid_rows(gsm.gbid_rows(version), gbid_names)
    tables["button_maps.inc"] = game_button_maps.generate_buttons_version(ROOT, version)
    tables.update(gameplay_tables(image, relative_relocs(image), version))
    tables["issuer_mapping.inc"] = issuer_mapping(image, version)

    if tables.keys() != manifest["includes"].keys():
        raise ValueError(f"generated include inventory differs from manifest: "
                         f"{sorted(tables.keys() ^ manifest['includes'].keys())}")
    pins = manifest["versions"].get(version, {})
    verified, differ, unverified = [], [], []
    for name, text in sorted(tables.items()):
        pin = pins.get("includes", {}).get(name)
        (unverified if pin is None else verified if digest(text.encode()) == pin else differ).append(name)
    if pins.get("lua_evidence_sha256") not in (None, digest(evidence.encode())):
        differ.append("SWIG evidence")

    outputs = {INCLUDES / name: text.encode() for name, text in tables.items()}
    outputs[ROOT / "build/try/lua_wrapper_evidence/tables.evidence.json"] = evidence.encode()
    for path, content in outputs.items():
        if path.is_file() and path.read_bytes() == content:
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
    print(f"{version} only: {len(tables)} local data includes written.")
    print(f"  match the {version} pins: {', '.join(verified) or '-'}")
    print(f"  differ from the {version} pins: {', '.join(differ) or '-'}")
    print(f"  not pinned for {version} (2.6.2 pins them from its .nss): {', '.join(unverified) or '-'}")
    print("Next: python3 tools/bootstrap_protobuf.py (the protobuf bindings).")
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("game", type=Path, nargs="?", help="extracted directory containing exefs/ and romfs/")
    parser.add_argument("--version", choices=sorted(RAW_TABLES),
                        help="game version the includes are for (default: tools/config.toml default_version)")
    parser.add_argument("--raw-tables", metavar="VERSION", choices=sorted(RAW_TABLES),
                        help="only write the fixed-size attribute/particle tables from data/VERSION/main.elf")
    parser.add_argument("--check", action="store_true", help="with --raw-tables: compare, write nothing")
    parser.add_argument("--only", metavar="VERSION", choices=sorted(set(GAMEPLAY) - {"2.6.2"}),
                        help="generate every include from data/VERSION/main.elf alone, with no 2.6.2 dump "
                             "(GAME, if given, is that version's folder; its exefs/main is converted when "
                             "main.elf is missing)")
    parser.add_argument("--no-switch", action="store_true",
                        help="generate desktop v1 inputs from PS4 metadata and source, not a console executable")
    parser.add_argument("--desktop-preview", type=Path, metavar="OUT",
                        help="write private preview outputs to OUT, not into the source tree")
    parser.add_argument("--desktop-component", action="append",
                        choices=("small", "tables", "sno", "lua", "attributes", "protobuf"),
                        help="generate just this component in preview mode (repeatable)")
    parser.add_argument("--nso", type=Path, help="alternative location of the compressed NSO for setup")
    parser.add_argument("--objdump", default="llvm-objdump")
    compiler = parser.add_mutually_exclusive_group()
    compiler.add_argument("--protoc", help="path to the open-source 2.6.0 compiler")
    compiler.add_argument("--build-protoc", action="store_true", help="download and build the pinned public compiler when needed")
    compiler.add_argument("--bindings-from", type=Path,
                          help="migrate previously generated private bindings with matching SHA-256 hashes")
    compiler.add_argument("--protoc-archive", type=Path, help="build from a local protobuf-2.6.0.tar.bz2 release archive")
    args = parser.parse_args()
    if args.no_switch:
        import desktop_bootstrap
        if args.game is None:
            parser.error("--no-switch requires the staged PS4 metadata folder")
        if args.raw_tables or args.only or args.nso or args.version or args.bindings_from or args.check:
            parser.error("--no-switch cannot be combined with an executable-derived bootstrap option")
        if args.desktop_component and not args.desktop_preview:
            parser.error("--desktop-component requires --desktop-preview")
        components = args.desktop_component or desktop_bootstrap.COMPONENTS
        try:
            compiler_path = args.protoc
            if "protobuf" in components:
                if args.build_protoc or args.protoc_archive:
                    compiler_path = str(build_protoc(ROOT / "build", args.protoc_archive))
                if compiler_path and "/" in compiler_path:
                    compiler_path = str(Path(compiler_path).resolve())
                compiler_path = compiler_path or "protoc"
            count = desktop_bootstrap.run(ROOT, args.game, compiler_path, args.desktop_preview, components)
        except (ImportError, OSError, ValueError, KeyError, subprocess.CalledProcessError) as error:
            parser.exit(1, f"Desktop game-data bootstrap failed: {error}\n")
        print(f"{'Desktop preview' if args.desktop_preview else 'Desktop v1 bootstrap'}: {count} private files written.")
        return
    if args.desktop_preview or args.desktop_component:
        parser.error("desktop preview options require --no-switch")
    if (INCLUDES / ".desktop-v1").exists():
        parser.error("this worktree has desktop v1 bindings; use a separate worktree for the Switch bootstrap")
    if args.raw_tables:
        raise SystemExit(write_raw_tables(args.raw_tables, args.check))
    if args.only:
        try:
            raise SystemExit(bootstrap_version_only(args.only, args.game.resolve() if args.game else None))
        except (OSError, ValueError, KeyError) as error:
            parser.exit(1, f"Game-data bootstrap failed: {error}\n")
    if args.game is None:
        parser.error("the game directory is required (or pass --raw-tables VERSION)")
    # Subprocesses run in a private staging directory. Resolve relative tool paths up front.
    for option in ("protoc", "objdump"):
        tool = getattr(args, option)
        if tool and "/" in tool:
            setattr(args, option, str(Path(tool).resolve()))
    try:
        bootstrap(args)
    except (InputError, OSError, ValueError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"Game-data bootstrap failed: {error}\n")


if __name__ == "__main__":
    main()
