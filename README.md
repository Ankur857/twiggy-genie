
# Twiggy Genie

An MCP-enabled agentic AI food ordering platform.

## Overview

Twiggy Genie enables users to order food through
natural language using an integrated AI agent or
external MCP-compatible AI assistants.

## Tech Stack

- FastAPI
- PostgreSQL
- SQLAlchemy
- MCP
- LangGraph
- Next.js
- Tailwind CSS

## Current Progress

- [x] Project initialization
- [x] FastAPI backend setup
- [x] Restaurant dataset integration
- [x] Restaurant search API
- [x] Restaurant menu API
- [ ] PostgreSQL integration
- [ ] Authentication
- [ ] Cart management
- [ ] Order management
- [ ] Security and guardrails
- [ ] MCP server
- [ ] AI agent
- [ ] Frontend
- [ ] Testing and deployment

## Run Backend

cd backend

pip install -r requirements.txt

python -m uvicorn main:app --reload

## API Endpoints

- GET /
- GET /health
- GET /restaurants
- GET /restaurants/{restaurant_id}/menu
