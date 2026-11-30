# HCL Hackathon: Quad Core AI

Annual-report comparison tool for HCLTech, TCS and Infosys (FY2025-26).
Answers questions only from the reports, with page citations.

## Squad
| Name | GitHub | Role |
|------|--------|------|
| Banoth Kavya | @kavyabanoth | Retrieval and answering (R2) |
|  | | Data and ingestion |
|  |  | Chart and app (R1) |
| Bhukya Anusha | @Anushabhukya  | Testing and docs |

# Annual Report Intelligence

An AI-powered platform for analyzing and comparing company annual reports. The application allows users to upload annual report PDFs, view extracted information, explore financial metrics, compare companies, and interact with a question-answering interface.

## Features

- PDF upload and validation
- Company and annual report overview
- Extracted information validation
- Financial comparison dashboard
- Interactive charts and tables
- Question-answering interface
- Modular backend integration
- Automated application testing

## Tech Stack

- Python
- Streamlit
- Pandas
- Plotly
- Pytest
- PDF processing libraries

## Project Structure

- `app.py` – Main Streamlit application
- `frontend/` – User interface, upload validation, extraction validation, dashboards, charts, and Q&A interface
- `integration/` – Adapters for connecting frontend components with backend modules
- `sample_data/` – Sample backend data and mock implementations
- `tests/` – Automated tests for application functionality
- `docs/` – Integration guide, test plan, and demo script
- `scripts/` – Supporting utility scripts

## Team Contributions

**Member 1 – PDF Extraction**
- Responsible for extracting information from uploaded annual report PDFs.

**Member 2 – Retrieval and Question Answering**
- Responsible for document retrieval and question-answering functionality.

**Member 3 – Financial Analysis**
- Responsible for processing financial metrics and comparing companies.

**Member 4 – Frontend, Integration and Testing**
- Designed and developed the Streamlit application interface.
- Implemented PDF upload and validation.
- Developed company and report overview sections.
- Created financial comparison dashboards with charts and tables.
- Developed the question-answering interface.
- Implemented extraction validation and frontend pipeline components.
- Created integration adapters to connect frontend components with backend modules.
- Added automated tests for frontend and integration workflows.
- Prepared integration documentation, test plans, and demo documentation.

## Installation and Execution

Clone the repository:

    git clone https://github.com/kavyabanoth/hcl-hackathon-quad-core-ai.git

Install dependencies:

    pip install -r requirements.txt

Run the application:

    streamlit run app.py

Run tests:

    pytest -q

## Documentation

Refer to the `docs/` directory for:
- Integration Guide
- Test Plan
- Demo Script

## Note

The complete application depends on the integration of all team members' backend modules. End-to-end functionality should be verified with the actual PDF extraction, financial analysis, and retrieval implementations.
_To be completed._

## Assumptions and notes
- Page citations use the PDF page number (position in the file).
