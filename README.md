# Rate My Professors Review Scraping
This is a simple utility to grab both the overall ratings of professors of a given school, as well as the individual reviews themsselves.

## Installation
First, clone the repository via
```bash
git clone https://github.com/mmerioles/scrape-rmp.git
```
Next, please install uv if you do not have this. Used for dependency and version management
```bash
# For mac/linux
curl -LsSf https://astral.sh/uv/install.sh | sh 

# For windows
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex" 
```
While in the project directory, run the following to sync your environment with needed dependencies
```bash
uv sync
```

## Usage
First in the main.py, change `SCHOOL_ID` to your unique schools ID. You can find this by going to the top of rate my professor website when searching, and seeing the id. The second parameter `SCHOOL_NAME` is just used for file labeling.
```bash
uv run main.py
```
Running this script will genereate school_reviews.csv and school_professors.csv in the main directory