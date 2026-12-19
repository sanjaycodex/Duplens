# 🔍 DupLens

> **Forensic Evidence Duplicate & Near-Duplicate Detection System**

DupLens is an advanced forensic triage tool designed for digital forensics investigations. It detects exact and near-duplicate images across different filenames, resolutions, compression levels, and format conversions using cryptographic hashing, perceptual hashing, and AI-powered analysis.

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![Python](https://img.shields.io/badge/python-3.9+-blue.svg)](https://www.python.org/downloads/)
[![React](https://img.shields.io/badge/react-18.3+-61DAFB.svg)](https://reactjs.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.104+-009688.svg)](https://fastapi.tiangolo.com/)

---

## 🎯 Key Features

- **🔐 Multi-Algorithm Hashing**: SHA-256 for exact duplicates, pHash + dHash for perceptual similarity
- **🕸️ Graph-Based Clustering**: Connected components and average-linkage clustering modes
- **🤖 AI-Powered Explanations**: Groq LLM integration for investigator notes (with template fallback)
- **📊 Comprehensive Evaluation**: Built-in dataset generation and accuracy metrics
- **🛡️ Production-Ready Security**: Input validation, rate limiting, CORS, path traversal protection
- **💾 Efficient Storage**: SQLite database with file-based image storage
- **🎨 Modern UI**: React 18 + TypeScript + Tailwind CSS interface

---

## 🏗️ Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                      Frontend (React)                        │
│  • Upload Interface  • Cluster Visualization  • Comparison   │
└──────────────────────────┬──────────────────────────────────┘
                           │ REST API
┌──────────────────────────▼──────────────────────────────────┐
│                   Backend (FastAPI)                          │
│  ┌─────────────┐  ┌──────────────┐  ┌──────────────┐       │
│  │  Hashing    │  │  Clustering  │  │  LLM Explain │       │
│  │  Engine     │  │  Engine      │  │  (Groq)      │       │
│  └─────────────┘  └──────────────┘  └──────────────┘       │
└──────────────────────────┬──────────────────────────────────┘
                           │
                    ┌──────▼──────┐
                    │   SQLite    │
                    │   Storage   │
                    └─────────────┘
```

---

## 🚀 Quick Start

### Prerequisites

- **Python 3.9+**
- **Node.js 16+**
- **pip** and **npm**

### 1️⃣ Backend Setup

```bash
cd backend
pip install -r requirements.txt

# Create .env file with your configuration
# See Environment Variables section below

# Run the FastAPI server
uvicorn app.main:app --reload
```

API documentation available at: `http://127.0.0.1:8000/docs`

### 2️⃣ Frontend Setup

```bash
cd frontend
npm install
npm run dev
```

Frontend available at: `http://localhost:5173`

---

## 🧪 Testing & Evaluation

### Run Tests

```bash
cd backend
pytest -v
```

### Generate Dataset & Evaluation

```bash
# Generate synthetic test dataset with variants
python eval/make_variants.py

# Run evaluation and generate metrics
python eval/evaluate.py
```

The evaluation generates:
- **Precision/Recall/F1 scores** vs SHA-256 baseline
- **Threshold sweep analysis** (0-64 range)
- **Per-edit-type performance** (resize, crop, compression, etc.)
- **False positive detection** using decoy images

---

## ⚙️ Configuration

### Backend Environment Variables

Create a `backend/.env` file:

```bash
# Core Detection Settings
DEFAULT_THRESHOLD=10.0        # Hamming distance threshold (0-64)
PHASH_WEIGHT=0.6             # pHash weight in similarity calculation
DHASH_WEIGHT=0.4             # dHash weight in similarity calculation
HASH_SIZE=8                  # Hash grid size (8x8 = 64-bit)
CLUSTER_MODE=connected       # Clustering: 'connected' or 'average'

# API & Security
ALLOWED_ORIGINS=http://localhost:5173
MAX_UPLOAD_FILE_BYTES=20971520    # 20MB max per file
MAX_FILES_PER_UPLOAD=100
MAX_STORED_IMAGES=1000
EXPLAIN_RATE_LIMIT_PER_MIN=30

# Optional: Groq LLM Integration
GROQ_API_KEY=                # Your Groq API key
GROQ_MODEL=llama-3.3-70b-versatile
ENABLE_VISION=false

# Admin Features
ADMIN_TOKEN=                 # Set for POST /reset access
```

### Frontend Environment Variables

Create a `frontend/.env` file (optional):

```bash
VITE_API_URL=http://localhost:8000
```

> ⚠️ **Security Note**: Never put API keys in frontend `.env` files. `VITE_*` variables are bundled into browser JavaScript.

---

## 📡 API Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| `GET` | `/health` | Service status and stored image count |
| `POST` | `/upload` | Upload and hash multiple images |
| `GET` | `/images` | List all stored images with hashes |
| `GET` | `/clusters` | Cluster images by similarity |
| `GET` | `/pair` | Compare two specific images |
| `GET` | `/pair/explain` | Get AI explanation for image pair |
| `GET` | `/cluster/explain` | Get AI explanation for cluster |
| `GET` | `/evaluation` | View evaluation metrics |
| `POST` | `/load-demo` | Load demo dataset |
| `POST` | `/reset` | Clear storage (admin-protected) |

Full API documentation: `http://127.0.0.1:8000/docs`

---

## 🔬 How It Works

### 1. Image Hashing

**SHA-256 (Cryptographic Hash)**
- Detects byte-perfect duplicates
- Changes if even 1 bit differs
- Used for exact duplicate identification

**pHash (Perceptual Hash)**
- Frequency-domain analysis (DCT)
- Resistant to scaling and JPEG compression
- 60% weight in similarity score

**dHash (Difference Hash)**
- Gradient-based hash
- Sensitive to structural changes
- 40% weight in similarity score

### 2. Similarity Scoring

```
Combined Distance = (0.6 × pHash_distance) + (0.4 × dHash_distance)

Similarity Score = 100 - (Combined_Distance / 64 × 100)

• Score = 100.0 → Exact SHA-256 match
• Score = 90-99 → Very similar (likely edited)
• Score < 90 → Different images
```

### 3. Clustering

**Connected Components Mode (default)**
- Links images if distance < threshold
- Forms clusters of related images
- Fast, finds all connected groups

**Average Linkage Mode**
- Hierarchical clustering
- Merges clusters based on average distance
- Stricter, reduces false positives

### 4. Classification

Clusters are labeled as:
- **Exact**: All images share identical SHA-256
- **Near-duplicate**: Visually similar, different bytes
- **Mixed**: Contains both exact duplicates and variants

---

## 📊 Performance Metrics

Based on evaluation with 40 base images + 440 variants + 20 decoys:

| Threshold | Mode | Precision | Recall | F1 Score | Clusters | False Positives |
|-----------|------|-----------|--------|----------|----------|-----------------|
| 10.0 | connected | 1.0000 | 0.7284 | 0.8429 | 40 | 0 |
| 12.0 | average | 1.0000 | 0.7277 | 0.8424 | 38 | 0 |

**Key Findings**:
- ✅ Zero false positives at recommended thresholds
- ✅ Detects 72%+ of modified variants
- ✅ Handles resize, crop, compression, brightness, grayscale

---

## 🛠️ Technology Stack

### Backend
- **FastAPI** - Modern Python web framework
- **Pillow** - Image processing
- **imagehash** - Perceptual hashing
- **NetworkX** - Graph algorithms
- **SQLite** - Lightweight database
- **Groq** - LLM API integration
- **Pydantic** - Data validation

### Frontend
- **React 18** - UI framework
- **TypeScript** - Type safety
- **Vite** - Build tool
- **Tailwind CSS** - Styling
- **Recharts** - Data visualization
- **React Router** - Navigation

---

## 📁 Project Structure

```
duplens/
├── backend/
│   ├── app/
│   │   ├── main.py              # FastAPI application
│   │   ├── config.py            # Configuration management
│   │   ├── storage.py           # SQLite database layer
│   │   ├── schemas.py           # Pydantic models
│   │   └── core/
│   │       ├── hashing.py       # SHA-256, pHash, dHash
│   │       ├── similarity.py    # Similarity scoring
│   │       ├── cluster.py       # Graph clustering
│   │       ├── classify.py      # Cluster classification
│   │       └── explain.py       # LLM explanations
│   ├── eval/
│   │   ├── make_variants.py     # Dataset generation
│   │   └── evaluate.py          # Accuracy evaluation
│   ├── tests/                   # Test suite
│   ├── data/                    # Images & results
│   └── requirements.txt
│
├── frontend/
│   ├── src/
│   │   ├── pages/               # Main views
│   │   ├── components/          # Reusable UI components
│   │   ├── api/                 # API client
│   │   └── context/             # React context
│   └── package.json
│
└── README.md
```

---

## 🎓 Use Cases

- **Digital Forensics**: Identify duplicate evidence across devices
- **Evidence Tampering Detection**: Find modified versions of images
- **Case Organization**: Group related visual evidence
- **Duplicate Detection**: Clean up large image collections
- **Chain of Custody**: Understand image relationships

---

## 🔐 Security Features

- ✅ Input validation (file type, size, format)
- ✅ Path traversal protection
- ✅ Rate limiting on LLM endpoints
- ✅ CORS configuration (no wildcard origins)
- ✅ Admin token for destructive operations
- ✅ Secret redaction in logs
- ✅ Storage quotas and limits

---

## 🤝 Contributing

Contributions are welcome! Please feel free to submit a Pull Request.

1. Fork the repository
2. Create your feature branch (`git checkout -b feature/AmazingFeature`)
3. Commit your changes (`git commit -m 'Add some AmazingFeature'`)
4. Push to the branch (`git push origin feature/AmazingFeature`)
5. Open a Pull Request

---

## 📄 License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.

---

## 👨‍💻 Author

**Sanjay**  
GitHub: [@sanjaycodex](https://github.com/sanjaycodex)

---

## 🙏 Acknowledgments

- **imagehash** library for perceptual hashing implementation
- **FastAPI** for the excellent web framework
- **Groq** for LLM API access
- Digital forensics community for inspiration

---

## 📞 Support

If you encounter any issues or have questions:
- 🐛 [Open an issue](https://github.com/sanjaycodex/Duplens/issues)
- 💬 [Start a discussion](https://github.com/sanjaycodex/Duplens/discussions)

---

<div align="center">

**Made with ❤️ for the Digital Forensics Community**

⭐ Star this repo if you find it useful!

</div>
