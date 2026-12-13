"""GSM8K subset — 10 grade-school math problems from OpenAI's GSM8K dataset.

Source: https://github.com/openai/grade-school-math
License: MIT

Each problem:
  - question: the math word problem
  - answer: full worked solution (not shown to model)
  - final_answer: the numeric answer for exact-match scoring
"""

GSM8K_PROBLEMS = [
    {
        "question": (
            "Janet's ducks lay 16 eggs per day. She eats three for breakfast every "
            "morning and bakes muffins for her friends every day with four. She "
            "sells the remainder at the farmers' market daily for $2 per fresh duck "
            "egg. How much in dollars does she make every day at the farmers' market?"
        ),
        "answer": (
            "Janet sells 16 - 3 - 4 = <<16-3-4=9>>9 duck eggs a day.\n"
            "She makes 9 * 2 = $<<9*2=18>>18 every day at the farmer's market."
        ),
        "final_answer": "18",
    },
    {
        "question": (
            "A robe takes 2 bolts of blue fiber and half that much white fiber. "
            "How many bolts in total does it take?"
        ),
        "answer": (
            "It takes 2/2=<<2/2=1>>1 bolt of white fiber.\n"
            "So the total amount of fabric is 2+1=<<2+1=3>>3 bolts of fabric."
        ),
        "final_answer": "3",
    },
    {
        "question": (
            "Josh decides to try flipping a house. He buys a house for $80,000 and "
            "then puts in $50,000 in repairs. This increased the value of the house "
            "by 150%. How much profit did he make?"
        ),
        "answer": (
            "The cost of the house and repairs came out to 80,000+50,000=<<80000+50000=130000>>$130,000.\n"
            "He increased the value of the house by 80,000*1.5=<<80000*1.5=120000>>120,000.\n"
            "So the new value of the house is 120,000+80,000=<<120000+80000=200000>>$200,000.\n"
            "So he made a profit of 200,000-130,000=<<200000-130000=70000>>$70,000."
        ),
        "final_answer": "70000",
    },
    {
        "question": (
            "James decides to run 3 sprints 3 times a week. He runs 60 meters each "
            "sprint. How many meters does he run a week?"
        ),
        "answer": (
            "He sprints 3*3=<<3*3=9>>9 times.\n"
            "So he runs 9*60=<<9*60=540>>540 meters."
        ),
        "final_answer": "540",
    },
    {
        "question": (
            "Every day, Wendi feeds each of her chickens three cups of mixed chicken "
            "feed, which contains sliced fruits and vegetable, oats, and wheat. She "
            "gives 9 of her chickens walnuts. If she has 25 chickens, how many cups "
            "of chicken feed does she use in one day?"
        ),
        "answer": (
            "The total amount of chicken feed is 25 * 3 = <<25*3=75>>75 cups of feed."
        ),
        "final_answer": "75",
    },
    {
        "question": (
            "Toulouse has twice as many sheep as Charleston. Charleston has 4 times "
            "as many sheep as Seattle. How many sheep do Toulouse, Charleston, and "
            "Seattle have combined if Seattle has 20 sheep?"
        ),
        "answer": (
            "Charleston has 4 * 20 = <<4*20=80>>80 sheep.\n"
            "Toulouse has 2 * 80 = <<2*80=160>>160 sheep.\n"
            "Together they have 20 + 80 + 160 = <<20+80+160=260>>260 sheep."
        ),
        "final_answer": "260",
    },
    {
        "question": (
            "Carla is downloading a 200 GB file. Normally she can download 2 GB/minute, "
            "but 40% of the way through the download, Windows forces a restart to "
            "install updates, which takes 20 minutes. Then Carla has to restart the "
            "download from zero. How many minutes does it take to download the file?"
        ),
        "answer": (
            "The first 40% of the download takes 200 * 0.4 / 2 = <<200*0.4/2=40>>40 minutes.\n"
            "Then the update takes 20 minutes.\n"
            "After the restart, she has to download the full 200 GB again which takes 200 / 2 = <<200/2=100>>100 minutes.\n"
            "So the total time is 40 + 20 + 100 = <<40+20+100=160>>160 minutes."
        ),
        "final_answer": "160",
    },
    {
        "question": (
            "John drives for 3 hours at a speed of 60 mph and then turns around "
            "because he forgets something at his house. He drives back home at 50 mph. "
            "How long did he drive in total?"
        ),
        "answer": (
            "The distance to the destination is 3 * 60 = <<3*60=180>>180 miles.\n"
            "The return trip takes 180 / 50 = <<180/50=3.6>>3.6 hours.\n"
            "The total time is 3 + 3.6 = <<3+3.6=6.6>>6.6 hours."
        ),
        "final_answer": "6.6",
    },
    {
        "question": (
            "A train travels 120 km in 2 hours. What is its average speed in km/h?"
        ),
        "answer": "The average speed is 120 / 2 = <<120/2=60>>60 km/h.",
        "final_answer": "60",
    },
    {
        "question": (
            "If a notebook costs $3 and a pen costs $1.50, how much do 4 notebooks "
            "and 6 pens cost?"
        ),
        "answer": (
            "4 notebooks cost 4 * 3 = $<<4*3=12>>12.\n"
            "6 pens cost 6 * 1.5 = $<<6*1.5=9>>9.\n"
            "Total: 12 + 9 = $<<12+9=21>>21."
        ),
        "final_answer": "21",
    },
]