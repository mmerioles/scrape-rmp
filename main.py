import rmp

SCHOOL_ID = 1079
SCHOOL_NAME = "ucsd"

professors = rmp.fetch_professors(SCHOOL_ID)
rmp.save_professors(professors, f"{SCHOOL_NAME}_professors.csv")

reviews = rmp.fetch_reviews(professors)
rmp.save_reviews(reviews, f"{SCHOOL_NAME}_reviews.csv")