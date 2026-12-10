"""TEST-ONLY seeded fuzz-case generator shared by the Task 8b differential tests (test_leak_check and
af-intake's test_locator_rules). Never imported by plugin code."""


FUZZ_INV = [chr(c) for c in (0x200E, 0x200F, 0x200B, 0x200C, 0x2066, 0x180E, 0xE0041, 0x034F, 0xFE0F, 0x00AD,
                             0x180B, 0x0001, 0x007F, 0x0085, 0x001C, 0x17B4, 0xFFF0, 0x2060, 0xFEFF, 0x061C,
                             0x1D173, 0x009F)]
FUZZ_ATOMS = ["K", "i", "m", " ", "L", "e", "a", "b", "B", "d", "c", "f", "4", "1", "%", "&", "#", ";", "x", "amp",
              "%41", "%20", "%2", "+", "&amp;", "&#x200E;", "&lrm;", "&rlm;", "&shy;", "&#8203;", "&#x2066;", "&zwj;",
              "%E2%80%8E", "%E2%80%8B", "%C2%AD", "&lt;", "<b>", "</b>", "<br>", "</td><td>", "<i></i>", "\n", "\t",
              chr(0xA0), "&#x", "&#"] + FUZZ_INV


def fuzz_cases(rnd, n):
    """Seeded (values, owner literals, text) cases: values and texts built from escapes, entities, tags and
    invisible characters, with values planted in the text and perturbed by marks, tags, spaces, '%' and '&'."""
    def rs(lo, hi):
        return "".join(rnd.choice(FUZZ_ATOMS) for _ in range(rnd.randint(lo, hi)))

    for _ in range(n):
        vals = {v.strip() for v in (rs(2, 8) for _ in range(rnd.randint(1, 6))) if len(v.strip()) >= 4}
        vals = vals or {"Kim Lee"}
        owners = {rs(2, 5) for _ in range(rnd.randint(0, 2))} | (
            {rnd.choice(sorted(vals))} if rnd.random() < 0.2 else set())
        if rnd.random() < 0.3:  # fix round 3: an owner literal that is a stripped and/or whitespace-free copy
            v = rnd.choice(sorted(vals))
            stripped = "".join(c for c in v if c not in FUZZ_INV)
            owners.add(rnd.choice((stripped, "".join(v.split()), "".join(stripped.split()))))
        text = rs(0, 40)
        for _ in range(rnd.randint(0, 3)):
            v = rnd.choice(sorted(vals))
            w = "".join(ch + (rnd.choice(FUZZ_INV + ["<b></b>", "<br>", " ", "%", "&", "&lrm;", "&#8203;", "&shy;",
                                                     "%&lrm;"]) if rnd.random() < 0.2 else "") for ch in v)
            p = rnd.randint(0, len(text))
            text = text[:p] + w + text[p:]
        yield vals, owners, text
