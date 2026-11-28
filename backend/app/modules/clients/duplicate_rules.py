"""Normalization shared by interactive and batch duplicate checks."""


def normalize_duplicate_value(name, value):
    if value is None:
        return ""
    if name == "phone":
        return "".join(char for char in value if char in "0123456789")
    if name == "tax_id":
        return "".join(value.split()).lower()
    return " ".join(value.split()).lower()
