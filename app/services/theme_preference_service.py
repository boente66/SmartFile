from __future__ import annotations


class ThemePreferenceService:
    THEMES = {"system", "smartfile", "light", "dark"}
    ACCENTS = {"blue", "green", "violet"}

    def __init__(self, database):
        self.database = database

    def get(self, user_id: int) -> dict[str, str]:
        row = self.database.fetch_one(
            "SELECT theme,accent_color FROM user_preferences WHERE user_id=?",
            (int(user_id),),
        )
        if row is None:
            return {"theme": "system", "accent_color": "blue"}
        return {"theme": row["theme"], "accent_color": row["accent_color"]}

    def save(self, user_id: int, theme: str, accent_color: str) -> dict[str, str]:
        if theme not in self.THEMES:
            raise ValueError("Tema inválido.")
        if accent_color not in self.ACCENTS:
            raise ValueError("Cor de destaque inválida.")
        current = self.database.fetch_one(
            "SELECT language FROM user_preferences WHERE user_id=?", (int(user_id),)
        )
        language = current["language"] if current else "pt_BR"
        with self.database.transaction() as connection:
            connection.execute(
                "INSERT INTO user_preferences(user_id,language,theme,accent_color) VALUES (?,?,?,?) "
                "ON CONFLICT(user_id) DO UPDATE SET theme=excluded.theme,accent_color=excluded.accent_color",
                (int(user_id), language, theme, accent_color),
            )
        return {"theme": theme, "accent_color": accent_color}
