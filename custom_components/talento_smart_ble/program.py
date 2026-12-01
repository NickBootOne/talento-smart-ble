MEMORY_SERVICE = "ec04000a-04da-47e5-add4-8ed1c9d52fec"
DIRECTION = "ec04000b-04da-47e5-add4-8ed1c9d52fec"
PACKAGE_COUNT = "ec04000c-04da-47e5-add4-8ed1c9d52fec"
CONTENT = "ec04000e-04da-47e5-add4-8ed1c9d52fec"
MAX_PACKETS = 2048
WEEKDAYS = ["zo", "ma", "di", "wo", "do", "vr", "za"]


DISPLAY_DAYS = ["ma", "di", "wo", "do", "vr", "za", "zo"]
LABELS = {
    "nl": {
        "days": {day: day for day in DISPLAY_DAYS}, "every_day": "Elke dag", "no_weekdays": "Geen weekdagen",
        "time_types": {"ZONSOPKOMST": "Zonsopkomst", "ZONSONDERGANG": "Zonsondergang"},
        "actions": {"AAN": "AAN", "UIT": "UIT", "PULS": "PULS", "CYCLUS": "CYCLUS", "WILLEKEURIG_AAN": "WILLEKEURIG AAN", "WILLEKEURIG_UIT": "WILLEKEURIG UIT"},
        "raw_offset": "offset {offset:+}, ruw", "duration": "duur {duration}, pauze {pause}",
        "more_periods": "+{count} datumperiodes in diagnostiek", "no_period": "Geen datumperiode opgehaald", "channel": "kanaal",
    },
    "en": {
        "days": dict(zip(DISPLAY_DAYS, ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"])), "every_day": "Every day", "no_weekdays": "No weekdays",
        "time_types": {"ZONSOPKOMST": "Sunrise", "ZONSONDERGANG": "Sunset"},
        "actions": {"AAN": "ON", "UIT": "OFF", "PULS": "PULSE", "CYCLUS": "CYCLE", "WILLEKEURIG_AAN": "RANDOM ON", "WILLEKEURIG_UIT": "RANDOM OFF"},
        "raw_offset": "offset {offset:+}, raw", "duration": "duration {duration}, pause {pause}",
        "more_periods": "+{count} date ranges in diagnostics", "no_period": "No date range retrieved", "channel": "channel",
    },
}


def display_language(language):
    """Dutch for Dutch Home Assistant installations, English otherwise."""
    return "nl" if str(language or "").lower().startswith("nl") else "en"


def display_days(days, language="nl"):
    labels = LABELS[display_language(language)]
    ordered = [day for day in DISPLAY_DAYS if day in days]
    if len(ordered) == 7:
        return labels["every_day"]
    groups = []
    for day in ordered:
        index = DISPLAY_DAYS.index(day)
        if groups and index == groups[-1][-1] + 1:
            groups[-1].append(index)
        else:
            groups.append([index])
    names = [[labels["days"][DISPLAY_DAYS[index]] for index in group] for group in groups]
    result = ", ".join(f"{group[0]}–{group[-1]}" if len(group) > 2 else ", ".join(group) for group in names)
    if not result:
        return labels["no_weekdays"]
    return result[:1].upper() + result[1:]


def display_date(parts):
    return "-".join("*" if parts[key] is None else str(parts[key]).zfill(4 if key == "year" else 2) for key in ["day", "month", "year"])


def display_moment(rule, labels):
    if rule["time_type"] == "TIJD":
        moment = rule["time"]
        return moment[:-3] if moment.endswith(":00") else moment
    moment = labels["time_types"].get(rule["time_type"], rule["time_type"])
    return f"{moment} ({labels['raw_offset'].format(offset=rule['offset_raw'])})"


def build_display(programs, language="nl"):
    labels = LABELS[display_language(language)]
    rows = []
    duplicates = 0
    for program in programs:
        unique = []
        for rule in program["rules"]:
            if rule in unique:
                duplicates += 1
                continue
            unique.append(rule)
            action = labels["actions"].get(rule["action"], rule["action"].replace("_", " "))
            if "duration" in rule:
                action += " · " + labels["duration"].format(duration=rule["duration"], pause=rule["pause"])
            periods = "; ".join(f"{display_date(period['start'])} – {display_date(period['end'])}" for period in program["date_ranges"][:2])
            if len(program["date_ranges"]) > 2:
                periods += f" ({labels['more_periods'].format(count=len(program['date_ranges']) - 2)})"
            rows.append({
                "program": program["name"], "days": display_days(rule["weekdays"], language),
                "time": display_moment(rule, labels), "action": action, "channel": ", ".join(map(str, rule["channels"])),
                "period": periods or labels["no_period"], "has_period": bool(periods),
            })
    return {"display_rows": rows[:30], "display_rule_count": len(rows), "display_truncated": len(rows) > 30, "duplicate_rule_count": duplicates}


def text(value):
    return value.split(b"\x00", 1)[0].decode("cp1252", errors="replace")


def clock(value):
    hours, minutes = value[0] & 31, value[1] & 63
    seconds = value[2] & 63 if len(value) == 3 else 0
    if hours > 23 or minutes > 59 or seconds > 59 or value[0] & 224:
        raise ValueError("unsupported_time_encoding")
    return f"{hours:02}:{minutes:02}:{seconds:02}"


def date_parts(value):
    year, month, day = value
    if month != 255 and not 1 <= month <= 12 or not 1 <= day <= 31:
        raise ValueError("invalid_program_date")
    return {"year": None if year == 255 else 1900 + year, "month": None if month == 255 else month, "day": day}


def decode_rule(packet):
    action = {16: "AAN", 8: "UIT", 4: "PULS", 2: "CYCLUS", 17: "WILLEKEURIG_AAN", 9: "WILLEKEURIG_UIT"}.get(packet[2] & 31)
    time_type = {0: "TIJD", 64: "ZONSOPKOMST", 32: "ZONSONDERGANG"}.get(packet[2] & 96)
    if action is None or time_type is None:
        raise ValueError("unknown_rule_type")
    rule = {
        "action": action, "time_type": time_type,
        "channels": [index + 1 for index in range(8) if packet[3] & (1 << index)],
        "weekdays": [name for index, name in enumerate(WEEKDAYS) if packet[5] & (1 << index)],
        "offset_raw": int.from_bytes(packet[4:5], "little", signed=True),
        "astro_flags_hex": f"{packet[0] & 224:02x}",
    }
    if time_type == "TIJD":
        rule["time"] = clock(packet[6:8])
    if action in ("PULS", "CYCLUS"):
        rule["duration"] = clock(packet[8:11])
        rule["pause"] = clock(packet[11:14])
    return rule


def decode_program(packets, language="nl"):
    programs = {}
    warnings = []
    channel_names = []
    for index, packet in enumerate(packets):
        if len(packet) != 14:
            raise ValueError("expected_14_byte_program_packet")
        kind = packet[0] & 28
        identifier = ((packet[0] & 1) << 8) | packet[1]
        if kind == 0:
            if identifier in programs:
                raise ValueError("duplicate_program_header")
            programs[identifier] = {
                "id": identifier, "name": text(packet[2:13]), "priority": packet[13],
                "date_ranges": [], "rules": [], "date_range_flag": bool(packet[0] & 2),
            }
            if any(value >= 128 for value in packet[2:13].split(b"\x00", 1)[0]):
                warnings.append({"packet": index, "reason": "name_encoding_requires_verification"})
        elif kind == 12:
            channel_names.append({"channel_raw": packet[1], "name": text(packet[2:])})
    for index, packet in enumerate(packets):
        kind = packet[0] & 28
        identifier = ((packet[0] & 1) << 8) | packet[1]
        if kind in (0, 12):
            continue
        program = programs.get(identifier)
        if program is None:
            warnings.append({"packet": index, "reason": "missing_program_header"})
            continue
        if kind == 4:
            try:
                program["date_ranges"].append({"start": date_parts(packet[2:5]), "end": date_parts(packet[5:8])})
            except ValueError as error:
                warnings.append({"packet": index, "reason": str(error)})
        elif kind == 8:
            try:
                program["rules"].append(decode_rule(packet))
                if packet[0] & 224:
                    warnings.append({"packet": index, "reason": "astro_correction_flags_not_interpreted"})
            except ValueError as error:
                warnings.append({"packet": index, "reason": str(error)})
        else:
            warnings.append({"packet": index, "reason": "unknown_packet_type"})
    labels = LABELS[display_language(language)]
    overview = []
    for program in programs.values():
        for rule in program["rules"]:
            days = ",".join(labels["days"][day] for day in DISPLAY_DAYS if day in rule["weekdays"])
            action = labels["actions"].get(rule["action"], rule["action"])
            overview.append(f"{program['name'][:20]}: {days} {display_moment(rule, labels)} {action} {labels['channel']} {','.join(map(str, rule['channels']))}")
        if program["date_range_flag"] and not program["date_ranges"]:
            warnings.append({"program": program["id"], "reason": "date_range_flag_without_decoded_range"})
    summaries = [
        {"id": item["id"], "name": item["name"], "priority": item["priority"], "rule_count": len(item["rules"]), "date_ranges": item["date_ranges"][:2], "date_ranges_truncated": len(item["date_ranges"]) > 2}
        for item in list(programs.values())[:20]
    ]
    return {
        **build_display(list(programs.values()), language),
        "program_count": len(programs), "rule_count": sum(len(item["rules"]) for item in programs.values()),
        "programs": list(programs.values()), "channel_names": channel_names,
        "complete": not warnings, "warnings": warnings,
        "overview": overview[:30], "overview_truncated": len(overview) > 30,
        "program_summaries": summaries, "program_summaries_truncated": len(programs) > 20,
        "raw_packets": [packet.hex() for packet in packets],
    }
