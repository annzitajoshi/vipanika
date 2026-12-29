
# VIPANIKA (വിപണിക)
### AI-Powered MSME Business Digital Twin

**KLWIC Business Analytics Hackathon**  
Theme: Empowering MSMEs through Data-Driven Intelligence

## Basic Details

**Team Name:** Hacksmiths

**Team Members:**

- Neeraja Rajesh - Adi Shankara Institute of Engineering and Technology
- Nandana Pradeesh - Adi Shankara Institute of Engineering and Technology
- Annzita Joshi - Adi Shankara Institute of Engineering and Technology
- Muhammed Sameem V N - Adi Shankara Institute of Engineering and Technology              

**Hosted Project Link (if available):** NILL

## Project Description

VIPANIKA (വിപണിക) is an AI-powered business analytics platform designed to empower Micro, Small and Medium Enterprises (MSMEs) through data-driven intelligence. It helps business owners understand their business performance, forecast future demand, optimise inventory and make smarter business decisions through interactive analytics and intelligent recommendations.

## Problem Statement

Small and medium businesses often rely on manual records, spreadsheets and personal experience to manage their operations. They face difficulties in analysing sales trends, predicting customer demand, managing inventory and understanding their financial performance.

Limited access to affordable analytics tools makes it challenging for MSMEs to identify business opportunities, reduce operational costs and make informed decisions.

## Proposed Solution

VIPANIKA provides an integrated Business Digital Twin that creates a digital representation of a business using its operational data.

The platform analyses business information and presents meaningful insights through interactive dashboards, demand forecasting, inventory monitoring and AI-powered recommendations.

Its What-if Simulator allows business owners to test different business decisions, such as changing product prices or purchase quantities, and understand their potential impact before implementing them in real life.

## Key Features

- **Business Analytics Dashboard:** Provides an overview of revenue, gross profit, sales performance and inventory value.
- **Sales and Revenue Analysis:** Tracks sales performance and identifies revenue trends.
- **Smart Inventory Management:** Monitors stock levels and identifies products that require replenishment.
- **Demand Forecasting:** Estimates future product demand using historical sales patterns.
- **What-if Business Simulator:** Allows users to test business scenarios and compare their potential financial impact.
- **AI Business Copilot:** Provides intelligent business insights and actionable recommendations.
- **Customer and Credit Management:** Helps monitor customer information, outstanding payments and credit balances.
- **Festival Demand Planner:** Supports demand and inventory planning around seasonal events and festivals.
- **CSV Data Import:** Allows businesses to upload their existing data for analysis.

## Technical Details

- **Languages:** JavaScript / TypeScript, Python [confirm actual implementation]
- **Frameworks and Libraries:** React, Vite, Tailwind CSS, Recharts [confirm actual implementation]
- **Database and Tools:** PostgreSQL, FastAPI, Git, GitHub, Google Stitch and Google Antigravity [confirm actual implementation]

### System Architecture

VIPANIKA follows a modular architecture that connects the user interface with business data processing, analytics and forecasting services.

**System Workflow:**

1. Business owners upload their business data through CSV files.
2. The backend validates and processes the uploaded data.
3. Business data is stored and organised in the database.
4. Analytics and forecasting services analyse the processed information.
5. AI and recommendation services generate useful business insights.
6. Results are presented through interactive dashboards and visualisations.
7. Business owners can explore different scenarios using the What-if Simulator.

**Architecture Flow:**

Business Owner  
↓  
VIPANIKA Web Application  
↓  
Data Upload and Validation  
↓  
Backend API and Business Logic  
↓  
Database  
↓  
Analytics and Forecasting Engine  
↓  
AI Recommendations and What-if Simulation  
↓  
Interactive Dashboard and Business Insights

## Data Analytics and AI

- **Dataset:** Business-related data such as sales transactions, products, inventory, customers, purchases and expenses. Synthetic datasets may be used for demonstration and testing.

- **Data Analysis:** Processes business data to identify sales trends, product performance, inventory conditions, revenue patterns and customer-related insights.

- **AI and Forecasting:** Uses demand forecasting techniques and business analytics methods to estimate future demand and support business planning. Forecasting models and their evaluation methods will be documented based on the actual implementation.

- **Insights and Recommendations:** Identifies low-stock products, potential demand changes and business performance patterns. Provides actionable recommendations to support inventory planning, sales improvement and better financial decisions.

## Business Impact

VIPANIKA helps MSMEs move from manual, experience-based decision-making towards data-driven business management.

The platform can help businesses:

- Improve sales and demand planning.
- Reduce overstocking and stock shortages.
- Identify slow-moving and high-performing products.
- Improve inventory utilisation.
- Understand revenue and profitability trends.
- Make better purchasing and pricing decisions.
- Reduce operational inefficiencies.

Its modular architecture makes it adaptable to different types of small businesses, including grocery stores, stationery shops, boutiques and local retailers. It can be scaled by integrating additional business datasets, analytics services and forecasting capabilities.

## Installation and Setup

### Prerequisites

- Node.js and npm
- Python 
- Git
- PostgreSQL 

### Installation

Clone the repository:

```bash
git clone https://github.com/annzitajoshi/vipanika
cd [PROJECT_FOLDER]
```

Install frontend dependencies:

```bash
cd frontend
npm install
```

Install backend dependencies:

```bash
cd ../backend
pip install -r requirements.txt
```

### Run

Start the backend:

```bash
cd backend
uvicorn app.main:app --reload
```

Start the frontend in another terminal:

```bash
cd frontend
npm run dev
```

Open the local frontend URL displayed in the terminal, usually:

```text
http://localhost:5173
```

**Configuration and Sample Data:**

- Configure the database connection using environment variables.
- Create a `.env` file using the provided `.env.example` if available.
- Import the sample CSV datasets using the application's data upload interface.
- Never commit passwords, API keys or other sensitive credentials to GitHub.

*Note: Update the commands and folder paths according to the final repository structure.*

## Screenshots

### Dashboard

[Dashboard Screenshot] <img width="1523" height="712" alt="Screenshot 2026-12-29 135309" src="https://github.com/user-attachments/assets/d6373934-6307-4402-818b-19a297c2ba6d" />


An overview of business performance featuring revenue, gross profit, sales trends, inventory alerts and AI-powered business insights.

### Key Feature – What-if Simulator

[What-if Simulator Screenshot]<img width="1523" height="712" alt="Screenshot 2026-12-29 135309" src="https://github.com/user-attachments/assets/fd32f975-d8d2-4e85-82ed-7bcebd24ea0e" />


Allows business owners to experiment with different business scenarios and understand their potential impact on profitability, inventory and cash requirements.

## Project Demo

[Add project demonstration video or hosted application link]

## Team Contributions

- **[Annzita Joshi]:** [Frontend design and development]
- **[Nandana Pradeesh]:** [Backend development and database management]
- **[Neeraja Rajesh]:** [Data analytics, forecasting and AI integration]
- **[Muhammed Sameem V N]:** [Testing, documentation and presentation]

