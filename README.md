# FindOra - Smart Lost & Found Portal

FindOra is a professional college lost and found management system built with Streamlit, SQLite, and Python. It supports photo uploads, smart matching, analytics, notifications, favorites, and item recovery workflows.

## Key Features

## LIVE LINK : https://findora-smart-lost-and-found-sytem-8ffcqof8fdbvedeizv6dn7.streamlit.app/

### Core Functionality

- User registration and authentication with secure password hashing
- Photo uploads for lost and found items
- Advanced search by item type, color, location, description, reporter, category, and condition
- Smart matching between lost and found reports
- Search results with Claim / Contact Finder and Contact Owner options
- Match Engine with a Contact Finder option
- Responsive Streamlit interface

### Extended Features

- Analytics dashboard with recovery rate, open cases, item trends, and activity metrics
- Match visualization with confidence scores and photo comparison
- Recent reports feed
- Photo gallery
- Favorites
- Notifications for recovery requests
- Trending items
- Top finders leaderboard
- Personal reports view

## Technologies Used

| Component | Technology |
| --- | --- |
| Language | Python |
| Frontend | Streamlit |
| Database | SQLite |
| Data Display | Pandas |
| Authentication | SHA256 password hashing |

## Setup And Installation

### Prerequisites

- Python 3.9 or higher
- pip package manager

### Installation Steps

1. Open the project folder:

```bash
cd Lost&Found_Management
```

2. Install dependencies:

```bash
pip install -r requirements.txt
```

3. Run the app:

```bash
streamlit run app.py
```

4. Open the browser URL shown by Streamlit, usually:

```text
http://localhost:8501
```

## Project Structure

```text
Lost&Found_Management/
|-- app.py              # Main Streamlit application
|-- findora.db          # SQLite database used by the app
|-- images/             # Uploaded item photos
|-- requirements.txt    # Python dependencies
|-- README.md           # Project documentation
```

## How To Use

### For Students Who Lost Items

1. Create an account from the Register page.
2. Add a lost item from Report Lost.
3. Upload a clear photo and enter useful identifying details.
4. Search found items from the Search page or open the Match Engine.
5. On a found item, choose your lost report and click **Claim / Contact Finder**.
6. The finder receives an in-app notification and the finder contact details are shown for pickup verification.

### For Students Who Found Items

1. Add a found item from Report Found.
2. Upload a clear photo.
3. If you see a lost report that matches what you found, click **Contact Owner** from Search.
4. Check notifications for recovery requests.
5. Use analytics and records to track item recovery.

## Recovery Flow

FindOra does not use a separate claiming page. The recovery flow happens from Search and Match Engine:

1. A student signs in and reports their lost item.
2. The student searches found reports.
3. On a matching found item, the student selects their own lost report and clicks **Claim / Contact Finder**.
4. FindOra stores the recovery request in SQLite, notifies the finder in-app, and shows the finder contact details for verification and pickup.
5. If a finder is browsing lost reports, they can click **Contact Owner** to notify the owner and view owner contact details.

## Smart Matching Algorithm

| Factor | Points |
| --- | --- |
| Category match | +35 |
| Color match | +20 |
| Location match | +20 |
| Description keywords | +5 each, max +25 |

Minimum threshold: 45 percent confidence.

## Security Features

- SHA256 password hashing
- Unique roll number validation
- Streamlit session management
- User-specific notifications and favorites
- SQLite file-based storage

## Future Enhancements

- ML-based image similarity
- Email notifications
- GPS location tagging
- In-app messaging
- Mobile app version

**FindOra - Because belongings deserve to come home.**
