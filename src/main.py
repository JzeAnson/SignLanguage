from __future__ import annotations

from src.ui import ASLTranslatorApp


def main() -> None:
    app = ASLTranslatorApp(models_dir="models")
    app.mainloop()


if __name__ == "__main__":
    main()