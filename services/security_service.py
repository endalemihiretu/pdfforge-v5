"""
services/security_service.py
PDF Security — password protection, encryption, unlocking, permissions.

Uses pikepdf for AES-256 encryption and pypdf for unlocking.
"""

import os
import pikepdf
from pypdf import PdfReader, PdfWriter
from utils.files import generate_id, get_output_path


# ─── PROTECT PDF ─────────────────────────────────────────────────────────────

def protect_pdf(input_path: str, options: dict) -> str:
    """
    Password-protect a PDF with AES-256 encryption.

    options:
      user_password   (str)  — password to open the PDF
      owner_password  (str)  — password for full control (defaults to user_password)
      allow_print     (bool) — default True
      allow_copy      (bool) — default True
      allow_edit      (bool) — default True
      allow_annot     (bool) — default True
    """
    user_pw   = options.get("user_password",  "")
    owner_pw  = options.get("owner_password", user_pw or "owner")
    allow_print = options.get("allow_print", True)
    allow_copy  = options.get("allow_copy",  True)
    allow_edit  = options.get("allow_edit",  True)
    allow_annot = options.get("allow_annot", True)

    if not user_pw and not owner_pw:
        raise ValueError("At least one password must be provided")

    # Build permissions
    perms = pikepdf.Permissions(
        print_lowres    = allow_print,
        print_highres   = allow_print,
        extract         = allow_copy,
        extract_accessibility = True,
        modify_annotation = allow_annot,
        modify_other    = allow_edit,
        modify_assembly = allow_edit,
        modify_form     = allow_edit,
    )

    encryption = pikepdf.Encryption(
        owner   = owner_pw,
        user    = user_pw,
        R       = 6,           # AES-256
        allow   = perms,
    )

    pdf = pikepdf.open(input_path)
    out = get_output_path(f"protected_{generate_id()}.pdf")
    pdf.save(out, encryption=encryption)
    pdf.close()
    return out


# ─── UNLOCK PDF ───────────────────────────────────────────────────────────────

def unlock_pdf(input_path: str, password: str = "") -> str:
    """
    Remove password protection from a PDF.
    Tries the provided password (and empty string) to unlock.
    """
    passwords_to_try = [password, ""]

    for pwd in passwords_to_try:
        try:
            pdf = pikepdf.open(input_path, password=pwd)
            out = get_output_path(f"unlocked_{generate_id()}.pdf")
            # Save without encryption
            pdf.save(out)
            pdf.close()
            return out
        except pikepdf.PasswordError:
            continue
        except Exception:
            continue

    raise ValueError("Incorrect password — could not unlock PDF")


# ─── ADD PERMISSIONS ONLY ─────────────────────────────────────────────────────

def set_permissions(input_path: str, options: dict, owner_password: str = "") -> str:
    """
    Set permission flags on a PDF without changing the open password.
    Useful for restricting print/copy on an already-open PDF.
    """
    return protect_pdf(input_path, {
        "user_password":  "",
        "owner_password": owner_password or "owner_" + generate_id()[:8],
        **options,
    })


# ─── CHECK ENCRYPTION ─────────────────────────────────────────────────────────

def check_encryption(input_path: str) -> dict:
    """Return encryption metadata for a PDF."""
    try:
        pdf = pikepdf.open(input_path)
        info = {
            "encrypted": False,
            "encryption_method": None,
            "permissions": None,
        }
        pdf.close()
        return info
    except pikepdf.PasswordError:
        return {
            "encrypted": True,
            "encryption_method": "password",
            "permissions": None,
        }
    except Exception as e:
        return {"encrypted": False, "error": str(e)}
