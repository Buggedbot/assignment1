"""Seed data for the popular movies and anime browse sections.

Loaded into the catalog_titles table on first startup (only when the
table is empty), so edits here apply to fresh databases.
"""

from sqlalchemy.orm import Session

from app.models import CatalogTitle

POPULAR_MOVIES = [
    ("The Shawshank Redemption", 1994, 9.3, "Drama",
     "A banker sentenced to life in Shawshank prison forms an unlikely friendship and never gives up hope."),
    ("The Godfather", 1972, 9.2, "Crime, Drama",
     "The aging patriarch of an organized crime dynasty transfers control of his empire to his reluctant son."),
    ("The Dark Knight", 2008, 9.0, "Action, Crime, Drama",
     "Batman faces the Joker, a criminal mastermind who plunges Gotham City into anarchy."),
    ("Inception", 2010, 8.8, "Action, Sci-Fi, Thriller",
     "A thief who steals corporate secrets through dream-sharing technology is given a final job: plant an idea."),
    ("Interstellar", 2014, 8.7, "Adventure, Drama, Sci-Fi",
     "Explorers travel through a wormhole in space in an attempt to ensure humanity's survival."),
    ("Parasite", 2019, 8.5, "Drama, Thriller",
     "Greed and class discrimination threaten the symbiotic relationship between two very different families."),
    ("The Matrix", 1999, 8.7, "Action, Sci-Fi",
     "A hacker learns the true nature of his reality and his role in the war against its controllers."),
    ("Pulp Fiction", 1994, 8.9, "Crime, Drama",
     "The lives of two mob hitmen, a boxer, and a pair of diner bandits intertwine in tales of violence and redemption."),
    ("Forrest Gump", 1994, 8.8, "Drama, Romance",
     "Decades of American history unfold through the eyes of an Alabama man with an extraordinary life."),
    ("Spirited Away", 2001, 8.6, "Animation, Adventure, Fantasy",
     "A young girl wanders into a world ruled by gods and witches, where humans are changed into beasts."),
]

POPULAR_ANIME = [
    ("Fullmetal Alchemist: Brotherhood", 2009, 9.1, "Action, Adventure, Fantasy",
     "Two brothers search for the Philosopher's Stone to restore their bodies after a failed alchemical ritual."),
    ("Attack on Titan", 2013, 9.0, "Action, Dark Fantasy",
     "Humanity fights for survival behind walls that keep out man-eating Titans — until the walls are breached."),
    ("Death Note", 2006, 8.9, "Mystery, Psychological, Thriller",
     "A student gains a notebook that kills anyone whose name is written in it, and a genius detective hunts him."),
    ("One Piece", 1999, 8.9, "Action, Adventure, Comedy",
     "Monkey D. Luffy and his pirate crew sail the Grand Line in search of the legendary One Piece treasure."),
    ("Demon Slayer: Kimetsu no Yaiba", 2019, 8.6, "Action, Dark Fantasy",
     "A kind-hearted boy becomes a demon slayer after his family is slaughtered and his sister is turned into a demon."),
    ("Steins;Gate", 2011, 8.8, "Sci-Fi, Thriller",
     "A self-proclaimed mad scientist discovers a way to send messages to the past, with devastating consequences."),
    ("Hunter x Hunter", 2011, 9.0, "Action, Adventure, Fantasy",
     "A young boy takes the deadly Hunter Exam to find his father, a legendary Hunter."),
    ("Jujutsu Kaisen", 2020, 8.5, "Action, Dark Fantasy",
     "A student swallows a cursed talisman and joins a secret school of sorcerers fighting curses."),
    ("Naruto", 2002, 8.4, "Action, Adventure, Fantasy",
     "An outcast ninja with a sealed demon inside him strives to become the leader of his village."),
    ("Cowboy Bebop", 1998, 8.9, "Sci-Fi, Space Western",
     "A ragtag crew of bounty hunters chases criminals across the solar system in 2071."),
]


def seed_catalog(db: Session) -> None:
    if db.query(CatalogTitle).first() is not None:
        return
    for kind, rows in (("movie", POPULAR_MOVIES), ("anime", POPULAR_ANIME)):
        for title, year, rating, genres, synopsis in rows:
            db.add(CatalogTitle(
                kind=kind, title=title, year=year,
                rating=rating, genres=genres, synopsis=synopsis,
            ))
    db.commit()
