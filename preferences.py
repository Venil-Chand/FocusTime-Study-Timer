"""Load and save the user's appearance, study goal, timer durations and alerts."""

from dataclasses import dataclass
import json

from diagnostics import describe, get_logger

logger = get_logger("preferences")


@dataclass(frozen=True)
class Preferences:
    theme: str = "Dark"
    daily_goal: int = 90
    study: int = 25
    short_break: int = 5
    long_break: int = 15
    sound: bool = True
    bring_to_front: bool = True
    auto_start_breaks: bool = False
    auto_start_study: bool = False

    snapshots_to_keep: int = 0
    daily_backup: bool = False
    weekly_goal: int = 630

    @classmethod
    def load(cls, path):
        if path is None:
            return cls(), ""
        try:
            saved = json.loads(path.read_text(encoding="utf-8-sig"))
            preferences = cls(**saved)
            if type(preferences.snapshots_to_keep) is not int or preferences.snapshots_to_keep not in (0, 7, 30):
                raise ValueError("Invalid backup retention")
            if preferences.theme not in ("Dark", "Light"):
                raise ValueError("Invalid theme")
            for value in (preferences.daily_goal, preferences.weekly_goal, preferences.study,
                          preferences.short_break, preferences.long_break):
                if type(value) is not int or value <= 0:
                    raise ValueError("Invalid duration")
                float(value * 60)
            for value in (preferences.sound, preferences.bring_to_front,
                          preferences.auto_start_breaks, preferences.auto_start_study,
                          preferences.daily_backup):
                if type(value) is not bool:
                    raise ValueError("Invalid switch setting")
        except FileNotFoundError:
            return cls(), ""  # Normal on the first run, so nothing to log.
        except (OSError, ValueError, TypeError, OverflowError, RecursionError) as error:
            logger.warning("Settings in %s could not be read, so defaults are used: %s",
                           path.name, describe(error))
            return cls(), "Saved settings could not be read. FocusTime is using defaults."
        return preferences, ""
