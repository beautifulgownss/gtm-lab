"""Normalization: turn messy values into comparable keys.

Dedupe is mostly a normalization problem. If two records produce the same key,
they are probably the same thing. Every rule here is a decision: write it down.
"""
import re

# Legal suffixes and filler words that don't identify a company
COMPANY_NOISE = r"\b(the|inc|incorporated|llc|ltd|limited|plc|corp|corporation|co|company|group|and sons)\b"


def normalize_domain(value):
    """'https://www.Cox.com/' -> 'cox.com'. Returns None for blanks."""
    if not value or not value.strip():
        return None
    d = value.strip().lower()
    d = re.sub(r"^[a-z]+://", "", d)   # drop http:// or https://
    d = re.sub(r"^www\.", "", d)        # drop www.
    d = d.split("/")[0]                 # drop any path or trailing slash
    return d or None


def normalize_company_name(value):
    """'  The Baxter, Inc. ' -> 'baxter'. Returns None for blanks."""
    if not value or not value.strip():
        return None
    n = value.lower()
    n = re.sub(r"[^\w\s]", " ", n)      # punctuation becomes space
    n = re.sub(COMPANY_NOISE, " ", n)   # remove legal suffixes and 'the'
    n = re.sub(r"\s+", " ", n).strip()  # collapse whitespace
    return n or None


def normalize_email(value):
    """' JANE.DOE@ACME.COM ' -> 'jane.doe@acme.com'. Returns None for blanks."""
    if not value or not value.strip():
        return None
    return value.strip().lower()


def email_domain(value):
    e = normalize_email(value)
    return e.split("@", 1)[1] if e and "@" in e else None
