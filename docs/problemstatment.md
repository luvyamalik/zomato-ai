Problem Statement: AI-Powered Restaurant Recommendation System (Zomato Use Case)
You are tasked with building an AI-powered restaurant recommendation service inspired by Zomato. The system should intelligently suggest restaurants based on user preferences by combining structured data with a Large Language Model (LLM).
1. Objective
Design and implement an application that:
- Takes user preferences (such as location, budget, cuisine, and ratings).
- Uses a real-world dataset of restaurants.
- Leverages an LLM to generate personalized, human-like recommendations.
- Displays clear and useful results to the user.
2. System Workflow
2.1 Data Ingestion
- Load and preprocess the Zomato dataset from Hugging Face.
- Dataset: Zomato Restaurant Recommendation Dataset
- Extract relevant fields such as:
  - Restaurant name
  - Location
  - Cuisine
  - Cost
  - Rating
  - Other relevant details
2.2 User Input
Collect user preferences:
- Location: e.g., Delhi, Bangalore
- Budget: Low, medium, high
- Cuisine: e.g., Italian, Chinese
- Minimum rating
- Additional preferences: e.g., family-friendly, quick service
2.3 Integration Layer
- Filter and prepare relevant restaurant data based on user input.
- Pass structured results into an LLM prompt.
- Design a prompt that helps the LLM reason and rank options.
2.4 Recommendation Engine
Use the LLM to:
- Rank restaurants.
- Provide explanations (why each recommendation fits).
- Optionally summarize choices.
2.5 Output Display
Present top recommendations in a user-friendly format:
- Restaurant Name
- Cuisine
- Rating
- Estimated Cost
- AI-generated explanation