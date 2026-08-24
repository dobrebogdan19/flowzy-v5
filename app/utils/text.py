def capitalize_name(name: str) -> str:
    """Capitalize the first letter of each space-separated word in a
    customer-supplied name, for display only — never changes what is
    stored. Does not lowercase the rest of each word, so "McDonald" is
    left as typed rather than mangled to "Mcdonald"."""
    if not name:
        return name
    return " ".join(w[:1].upper() + w[1:] if w else w for w in name.split(" "))
