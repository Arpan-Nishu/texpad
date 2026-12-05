"""Built-in Royal Academic 12pt project templates for TeXPad (TeX Live 2026basic compatible, zero pure black).
Unified IIT Guwahati SoAS report architecture shared identically across SoAS, APR, PhD Synopsis, and PhD Thesis.
"""

ROYAL_PREAMBLE = r"""\usepackage[utf8]{inputenc}
\usepackage[T1]{fontenc}
\usepackage{mathptmx}
\DeclareFontFamily{OMX}{ztmcm}{}\DeclareFontShape{OMX}{ztmcm}{m}{n}{<-> cmex10}{}
\renewcommand{\rmdefault}{ptm}
\renewcommand{\sfdefault}{ptm}
\renewcommand{\ttdefault}{ptm}
\usepackage{amsmath,amssymb}
\usepackage{graphicx}
\usepackage{booktabs}
\usepackage{setspace}
\usepackage[table]{xcolor}
\definecolor{primary}{RGB}{27,54,93}
\definecolor{iitgnavy}{RGB}{27,54,93}
\definecolor{docink}{RGB}{24,49,83}
\definecolor{secondary}{RGB}{138,36,56}
\definecolor{iitgcrimson}{RGB}{138,36,56}
\definecolor{iitgcobalt}{RGB}{29,78,176}
\definecolor{iitgteal}{RGB}{13,116,104}
\definecolor{accent}{RGB}{184,124,24}
\definecolor{iitggold}{RGB}{184,124,24}
\definecolor{rulecol}{RGB}{43,76,126}
\definecolor{softbg}{RGB}{240,245,252}
\color{docink}
\makeatletter
\let\default@color\current@color
\makeatother
\DeclareMathSizes{5}{12}{12}{12}
\DeclareMathSizes{6}{12}{12}{12}
\DeclareMathSizes{7}{12}{12}{12}
\DeclareMathSizes{8}{12}{12}{12}
\DeclareMathSizes{9}{12}{12}{12}
\DeclareMathSizes{10}{12}{12}{12}
\DeclareMathSizes{10.95}{12}{12}{12}
\DeclareMathSizes{11}{12}{12}{12}
\DeclareMathSizes{12}{12}{12}{12}
\DeclareMathSizes{14.4}{14.4}{12}{12}
\DeclareMathSizes{17.28}{17.28}{14.4}{12}
\DeclareMathSizes{20.74}{20.74}{17.28}{14.4}
\DeclareMathSizes{24.88}{24.88}{20.74}{17.28}
\let\tiny\normalsize
\let\scriptsize\normalsize
\let\footnotesize\normalsize
\let\small\normalsize"""

SOAS_UNIFIED_REPORT_SHELL = r"""\documentclass[12pt,a4paper]{report}
""" + ROYAL_PREAMBLE + r"""
\usepackage[a4paper,left=0.65in,right=0.65in,top=0.74in,bottom=0.78in]{geometry}
\usepackage{titlesec}
\usepackage{longtable}
\usepackage{array}
\usepackage{enumitem}
\usepackage[numbers,sort&compress]{natbib}
\usepackage[colorlinks=true,linkcolor=primary,citecolor=secondary,urlcolor=iitgcobalt]{hyperref}

\newcommand{\soasspacing}{\setstretch{1.6552}%
\setlength{\normalbaselineskip}{24pt}%
\setbox\strutbox=\hbox{\vrule height .7\normalbaselineskip depth .3\normalbaselineskip width 0pt}}

\makeatletter
\let\SOAS@arrayparboxrestore\@arrayparboxrestore
\def\@arrayparboxrestore{%
  \SOAS@arrayparboxrestore
  \setlength{\baselineskip}{24pt}%
  \setlength{\normalbaselineskip}{24pt}%
  \setbox\strutbox=\hbox{\vrule height 16.8pt depth 7.2pt width 0pt}%
}
\AtBeginDocument{%
  \def\@textsuperscript#1{\raisebox{0.55ex}{\normalsize\selectfont #1}}%
  \def\@textsubscript#1{\raisebox{-0.30ex}{\normalsize\selectfont #1}}%
  \color{docink}\global\let\default@color\current@color\arrayrulecolor{primary}%
}
\makeatother
\soasspacing

\DeclareTextSymbolDefault{\textbullet}{OMS}
\newcommand{\noheadhyph}{\raggedright\hyphenpenalty=10000\exhyphenpenalty=10000\relax}
\setlength{\emergencystretch}{3em}
\tolerance=300

\titleformat{\chapter}[display]
  {\normalfont\huge\bfseries\color{primary}}{\chaptertitlename\ \thechapter}{18pt}{\Huge\color{primary}\noheadhyph}
\titleformat{\section}[block]
  {\normalfont\Large\bfseries\color{primary}\noheadhyph}{\thesection}{1em}{}
\titleformat{\subsection}[block]
  {\normalfont\large\bfseries\color{secondary}\noheadhyph}{\thesubsection}{1em}{}
\titleformat{\subsubsection}[block]
  {\normalfont\normalsize\bfseries\color{primary}\noheadhyph}{\thesubsubsection}{1em}{}

\titlespacing*{\chapter}{0pt}{-20pt}{20pt}
\titlespacing*{\section}{0pt}{6pt}{2pt}
\titlespacing*{\subsection}{0pt}{4pt}{2pt}
\setlength{\parskip}{2pt}
\setlist{itemsep=1pt,topsep=2pt,parsep=0pt,partopsep=0pt,before={\sloppy\setlength{\emergencystretch}{4em}}}
\graphicspath{{figures/}}
"""


def _build_unified_iitg_report(milestone_subtitle, semester_label, abstract_body, include_lines):
    return (
        SOAS_UNIFIED_REPORT_SHELL
        + r"""
\begin{document}

\pagenumbering{roman}
\soasspacing

\begin{titlepage}
\singlespacing
\centering

\vspace*{2.2cm}

\large{\textit{"""
        + milestone_subtitle
        + r"""}} \\[0.6cm]
\large{\textit{on}} \\[0.8cm]

{\normalsize\bfseries\color{primary}TITLE OF THE DOCTORAL RESEARCH PROGRAMME:\\[0.25cm]
MULTI-SCALE COMPUTATIONAL ARCHITECTURE AND\\[0.25cm]
QUANTITATIVE ARCHIVAL VERIFICATION}

\vspace{1.2cm}

\textit{Submitted by} \\[0.3cm]
\textbf{\Large CANDIDATE NAME} \\[0.2cm]
(Roll Number)

\vspace{0.8cm}

\textbf{DOCTOR OF PHILOSOPHY} \\[0.25cm]
Department of Biosciences and Bioengineering

\vspace{0.8cm}

\textit{Under the guidance of} \\[0.3cm]
\textbf{Supervisor Name} \\[0.25cm]
Department of Chemical Engineering \\[0.15cm]
Indian Institute of Technology Guwahati \\[0.15cm]
Assam, India

\vfill

\IfFileExists{IIT_Guwahati_Logo.png}{\includegraphics[width=3.2cm]{IIT_Guwahati_Logo.png} \\[0.5cm]}{}

{\large\bfseries """
        + semester_label
        + r"""}

\end{titlepage}

\fontsize{12pt}{14.4pt}\selectfont
\soasspacing

\chapter*{Acknowledgment}
\addcontentsline{toc}{chapter}{Acknowledgment}
\noindent The author gratefully acknowledges the Indian Institute of Technology Guwahati for providing the academic and computational infrastructure supporting this doctoral research.

\clearpage
\chapter*{Abstract}
\addcontentsline{toc}{chapter}{Abstract}
"""
        + abstract_body
        + r"""

\clearpage
\phantomsection
\addcontentsline{toc}{chapter}{Table of Contents}
\setcounter{tocdepth}{2}
{\soasspacing\tableofcontents}

\clearpage
\phantomsection
\addcontentsline{toc}{chapter}{List of Figures}
{\soasspacing\listoffigures}

\clearpage
\phantomsection
\addcontentsline{toc}{chapter}{List of Tables}
{\soasspacing\listoftables}

\clearpage
\phantomsection
\addcontentsline{toc}{chapter}{List of Abbreviations}
{\fontsize{12pt}{14pt}\selectfont
\soasspacing
\noindent\textbf{\LARGE List of Abbreviations}\\[4pt]
\noindent{\color{primary}\rule{\textwidth}{0.4pt}}\\[6pt]
\begin{longtable}{>{\bfseries}p{2.8cm}p{5.0cm}>{\bfseries}p{2.8cm}p{5.0cm}}
  \toprule
  \textbf{Abbrev} & \textbf{Expansion} & \textbf{Abbrev} & \textbf{Expansion}\\
  \midrule
  \endfirsthead
  \toprule
  \textbf{Abbrev} & \textbf{Expansion} & \textbf{Abbrev} & \textbf{Expansion}\\
  \midrule
  \endhead
  FEA & Finite-Element Analysis & RMSE & Root Mean Square Error\\
  AUROC & Area Under the Receiver Operating Characteristic Curve & ECE & Expected Calibration Error\\
  \bottomrule
\end{longtable}
}

\clearpage
\setcounter{page}{1}
\pagenumbering{arabic}

"""
        + include_lines
        + r"""

\clearpage
\bibliographystyle{unsrtnat}
\bibliography{references}

\end{document}
"""
    )


SOAS_MAIN = _build_unified_iitg_report(
    "State-of-The-Art Seminar (SoAS) Report",
    "Semester 5 (July -- November 2026)",
    "This State-of-the-Art Seminar (SoAS) monograph synthesizes the peer-reviewed computational literature, establishes a formal taxonomy of unresolved methodological gaps, and defines prospective research objectives, mathematical formulations, and execution milestones. In strict accordance with Semester 5 governance, this document presents zero doctoral results.",
    "\\input{chapters/introduction}\n\\input{chapters/literature}\n\\input{chapters/objectives}\n\\input{chapters/methods}\n\\input{chapters/timeline}",
)

APR_MAIN = _build_unified_iitg_report(
    "Annual Progress Report (APR)",
    "Semester 6 (January -- April 2027)",
    "This Annual Progress Report (APR) documents Semester 6 computational progress following the unified IIT Guwahati SoAS report architecture, covering mathematical solver verification, curated archival benchmark evaluation, and upcoming doctoral milestones.",
    "\\input{chapters/introduction}\n\\input{chapters/methods}\n\\input{chapters/progress}\n\\input{chapters/timeline}",
)

SYNOPSIS_MAIN = _build_unified_iitg_report(
    "Ph.D. Thesis Synopsis Report",
    "Semester 7 (July -- November 2027)",
    "This doctoral synopsis summarizes the completed multi-scale computational methodology, archival verification across independent strata, and unified scholarly contributions prepared in the canonical IIT Guwahati SoAS report format.",
    "\\input{chapters/introduction}\n\\input{chapters/methods}\n\\input{chapters/contributions}",
)

THESIS_MAIN = _build_unified_iitg_report(
    "Doctoral Thesis",
    "Semester 7 (July -- November 2027)",
    "This doctoral thesis develops a unified computational architecture for multi-scale modeling and quantitative archival verification. Every chapter adheres to the canonical IIT Guwahati SoAS twelve-point Times typography, Royal Oxford Navy and Deep Sapphire Ink vector styling, and 24-point double-spaced scholarly presentation.",
    "\\input{chapters/introduction}\n\\input{chapters/literature}\n\\input{chapters/methods}\n\\appendix\n\\input{chapters/appendix}",
)

MTP_METADATA = r"""% Single-point configurable IIT Guwahati MTP Metadata Macros
\newcommand{\mtpTitle}{Master's Thesis Project Title}
\newcommand{\mtpSubtitle}{System Architecture, Methodology, and Empirical Verification}
\newcommand{\mtpAuthor}{[Candidate Name]}
\newcommand{\mtpRoll}{[Roll Number]}
\newcommand{\mtpDegree}{Master of Technology}
\newcommand{\mtpDept}{[Department / School / Centre]}
\newcommand{\mtpSupervisor}{[Prof.\ Supervisor Name]}
\newcommand{\mtpInstitute}{Indian Institute of Technology Guwahati}
\newcommand{\mtpMonthYear}{November 2026}
"""

MTP_MAIN = (
    SOAS_UNIFIED_REPORT_SHELL
    + r"""
\input{config/mtp_metadata}
\begin{document}
\pagenumbering{roman}
\soasspacing

\begin{titlepage}
\singlespacing
\centering
\vspace*{1.6cm}
{\large\bfseries\color{secondary}MASTER'S THESIS PROJECT (MTP) REPORT}\\[0.9cm]
{\Huge\bfseries\color{primary}\mtpTitle}\\[0.45cm]
{\Large\bfseries\color{docink}\mtpSubtitle}\\[1.1cm]
{\normalsize\itshape A report submitted in partial fulfilment of the requirements of the Master's Thesis Project}\\[0.9cm]
\textit{Submitted by}\\[0.25cm]
{\Large\bfseries\color{primary}\mtpAuthor}\\[0.15cm]
{\normalsize Roll No.: \mtpRoll}\\[0.25cm]
{\normalsize \mtpDegree, \mtpDept}\\[0.85cm]
\textit{Under the supervision of}\\[0.25cm]
{\large\bfseries\color{primary}\mtpSupervisor}\\[0.20cm]
{\normalsize \mtpInstitute}
\vfill
\IfFileExists{IIT_Guwahati_Logo.png}{\includegraphics[width=3.0cm]{IIT_Guwahati_Logo.png}\\[0.45cm]}{}
{\Large\bfseries\color{primary}\mtpInstitute}\\[0.15cm]
{\large\bfseries\color{secondary}\mtpMonthYear}
\end{titlepage}

\clearpage
\chapter*{Certificate}
\addcontentsline{toc}{chapter}{Certificate}
It is certified that the work contained in this Master's Thesis Project (MTP) report entitled \textbf{``\mtpTitle: \mtpSubtitle''} by \textbf{\mtpAuthor} (Roll No.\ \textbf{\mtpRoll}) has been carried out under my supervision at the \mtpInstitute\ and has not been submitted elsewhere for a degree.

\clearpage
\chapter*{Declaration}
\addcontentsline{toc}{chapter}{Declaration}
I declare that this written submission represents my ideas in my own words and that all cited sources have been referenced in accordance with academic integrity standards at the \mtpInstitute.

\clearpage
\chapter*{Abstract}
\addcontentsline{toc}{chapter}{Abstract}
This Master's Thesis Project (MTP) report specifies the problem motivation, literature review, system requirements, mathematical and architectural design, and evaluation methodology in twelve-point Royal Academic typography.

\clearpage
\phantomsection
\addcontentsline{toc}{chapter}{Table of Contents}
{\soasspacing\tableofcontents}

\clearpage
\setcounter{page}{1}
\pagenumbering{arabic}
\input{chapters/introduction}
\input{chapters/literature}
\input{chapters/design}
\input{chapters/evaluation}

\clearpage
\bibliographystyle{unsrtnat}
\bibliography{references}
\end{document}
"""
)

ARTICLE = r"""\documentclass[12pt,a4paper]{article}
""" + ROYAL_PREAMBLE + r"""
\usepackage{amsthm}
\usepackage[margin=2.5cm]{geometry}
\usepackage[colorlinks=true,linkcolor=iitgnavy,citecolor=iitgteal,urlcolor=iitgcrimson]{hyperref}
\setstretch{2.0}

\title{\textcolor{iitgnavy}{\textbf{Untitled Computational Manuscript}}}
\author{Your Name}
\date{\today}

\begin{document}
\maketitle

\begin{abstract}
This manuscript presents a reproducible computational formulation and systematic quantitative verification across curated benchmark scenarios. Full-size twelve-point typography, Royal Academic non-black vector styling, and double-spaced layout are enforced throughout all prose, tables, and mathematical expressions to satisfy institutional readability standards.
\end{abstract}

\section{Introduction}
\label{sec:intro}
Computational modeling provides deterministic verification of coupled physical and biological hypotheses across multi-scale benchmarks, as detailed in Section~\ref{sec:method}.

\section{Method}
\label{sec:method}
The governing energy relation is expressed in Eq.~\eqref{eq:einstein}:
\begin{equation}
  E = m c^2
  \label{eq:einstein}
\end{equation}
where $E$ denotes total energy, $m$ denotes rest mass, and $c$ denotes wave propagation speed in vacuum.

\end{document}
"""

PAPER_MAIN = r"""\documentclass[12pt,a4paper]{article}
""" + ROYAL_PREAMBLE + r"""
\usepackage[margin=2.5cm]{geometry}
\usepackage[numbers,sort&compress]{natbib}
\usepackage[colorlinks=true,linkcolor=iitgnavy,citecolor=iitgteal,urlcolor=iitgcrimson]{hyperref}
\setstretch{2.0}

\title{\textcolor{iitgnavy}{\textbf{Title of the Computational Manuscript}}}
\author{First Author\textsuperscript{1} and Second Author\textsuperscript{2,*}}
\date{}

\begin{document}
\maketitle
\noindent{\normalsize \textsuperscript{1}Department, Institution. \textsuperscript{2,*}Corresponding author: author@example.edu}\par\vspace{1em}

\begin{abstract}
\textbf{Objective:} We formulate a reproducible computational pipeline for quantitative benchmark evaluation across archival datasets.
\textbf{Methods:} Deterministic numerical solvers and calibrated statistical estimators are evaluated under cross-validation.
\textbf{Results:} Quantitative comparisons confirm consistent improvements in calibration and predictive accuracy across cohorts.
\textbf{Conclusion:} The framework establishes a transparent, auditable baseline for multi-scale biomedical computation.
\end{abstract}

\noindent\textbf{Keywords:} computational modeling; quantitative benchmark; calibration

\section{Introduction}
Prior studies have established foundational computational benchmarks for this domain~\cite{smith2020example}.

\section{Methods}
Model parameters are estimated deterministically under stratified cross-validation protocols.

\section{Results}
Baseline quantitative characteristics across benchmark strata are summarized in Table~\ref{tab:baseline}.

\begin{table}[htbp]
  \centering
  \caption{Summary of baseline benchmark characteristics.}
  \label{tab:baseline}
  \begin{tabular}{lcc}
    \toprule
    \textbf{Variable} & \textbf{Stratum A} & \textbf{Stratum B} \\
    \midrule
    Cohort index (years) & 45.2 & 47.8 \\
    Calibration error    & 0.024 & 0.031 \\
    \bottomrule
  \end{tabular}
\end{table}

\section{Discussion}
The observed concordance across strata supports robust out-of-sample generalization.

\section{Conclusion}
Deterministic parameterization yields reproducible predictions across independent benchmark partitions.

\bibliographystyle{unsrtnat}
\bibliography{references}

\end{document}
"""

BIB = r"""@article{smith2020example,
  author  = {Smith, John and Doe, Jane},
  title   = {A Reproducible Computational Benchmark Study},
  journal = {IEEE Journal of Biomedical and Health Informatics},
  year    = {2020},
  volume  = {24},
  number  = {3},
  pages   = {100--110},
  doi     = {10.1109/JBHI.2020.000001}
}
"""

CH = r"""\chapter{%s}
\label{ch:%s}

This chapter develops the %s within a reproducible computational framework~\cite{smith2020example}.
"""

BEAMER_PREAMBLE = r"""\documentclass[aspectratio=169,12pt]{beamer}
\usetheme{Madrid}
\usefonttheme{serif}
\usepackage[utf8]{inputenc}
\usepackage[T1]{fontenc}
\usepackage{mathptmx}
\DeclareFontFamily{OMX}{ztmcm}{}\DeclareFontShape{OMX}{ztmcm}{m}{n}{<-> cmex10}{}
\usepackage{amsmath,amssymb}
\usepackage{graphicx}
\usepackage{booktabs}
\usepackage{tikz}

\definecolor{iitgnavy}{RGB}{27,54,93}
\definecolor{docink}{RGB}{24,49,83}
\definecolor{iitgcrimson}{RGB}{138,36,56}
\definecolor{iitgteal}{RGB}{13,116,104}
\definecolor{iitggold}{RGB}{184,124,24}
\definecolor{softbg}{RGB}{240,245,252}
\definecolor{borderblue}{RGB}{43,76,126}

\usecolortheme[RGB={27,54,93}]{structure}
\setbeamercolor{normal text}{fg=docink,bg=white}
\setbeamercolor{structure}{fg=iitgnavy}
\setbeamercolor{palette primary}{bg=iitgnavy,fg=white}
\setbeamercolor{palette secondary}{bg=iitgcrimson,fg=white}
\setbeamercolor{palette tertiary}{bg=iitgteal,fg=white}
\setbeamercolor{titlelike}{parent=palette primary,fg=white,bg=iitgnavy}
\setbeamercolor{frametitle}{bg=iitgnavy,fg=white}
\setbeamercolor{block title}{bg=iitgnavy,fg=white}
\setbeamercolor{block body}{bg=softbg,fg=docink}
\setbeamercolor{alerted text}{fg=iitgcrimson}
\setbeamercolor{itemize item}{fg=iitgcrimson}
\setbeamercolor{itemize subitem}{fg=iitggold}
\setbeamerfont{title}{size=\Large,series=\bfseries}
\setbeamerfont{subtitle}{size=\normalsize}
\setbeamerfont{author}{size=\large}
\setbeamerfont{institute}{size=\normalsize}
\setbeamerfont{date}{size=\normalsize}
\setbeamerfont{frametitle}{size=\large,series=\bfseries}
\setbeamerfont{footline}{size=\normalsize}
\setbeamersize{text margin left=7mm,text margin right=7mm}
\setbeamertemplate{navigation symbols}{}
\setbeamertemplate{footline}{%
  \leavevmode%
  \hbox{%
    \begin{beamercolorbox}[wd=.70\paperwidth,ht=3.1ex,dp=1.2ex,leftskip=2.2ex]{palette primary}%
      \normalsize\insertshorttitle
    \end{beamercolorbox}%
    \begin{beamercolorbox}[wd=.30\paperwidth,ht=3.1ex,dp=1.2ex,rightskip=2.2ex,right]{palette secondary}%
      \normalsize Slide \insertframenumber{} / \inserttotalframenumber
    \end{beamercolorbox}}%
  \vskip0pt%
}

\newcommand{\kpicard}[3]{%
  \begin{tikzpicture}
    \node[draw=borderblue,line width=0.8pt,fill=softbg,rounded corners=3pt,inner sep=6pt,text width=\linewidth-14pt]{%
      {\normalsize\bfseries\textcolor{#1}{#2}}\par\vspace{2pt}%
      {\large\bfseries\textcolor{iitgnavy}{#3}}%
    };
  \end{tikzpicture}%
}

\DeclareMathSizes{10}{12}{12}{12}
\DeclareMathSizes{10.95}{12}{12}{12}
\DeclareMathSizes{12}{12}{12}{12}
\DeclareMathSizes{14.4}{14.4}{12}{12}
\DeclareMathSizes{17.28}{17.28}{14.4}{12}
\DeclareMathSizes{20.74}{20.74}{17.28}{14.4}
\DeclareMathSizes{24.88}{24.88}{20.74}{17.28}
\let\tiny\normalsize
\let\scriptsize\normalsize
\let\footnotesize\normalsize
\let\small\normalsize
"""

BEAMER = BEAMER_PREAMBLE + r"""
\title[IITG Executive Computational Seminar]{Executive Doctoral Presentation Title}
\subtitle{Multi-Scale Computational Architecture \& Archival Benchmark Verification}
\author{Your Name}
\institute{Indian Institute of Technology Guwahati}
\date{\today}

\begin{document}
\color{docink}

\begin{frame}
  \titlepage
\end{frame}

\begin{frame}{Executive Agenda \& Presentation Architecture}
  \tableofcontents
\end{frame}

\section{Motivation \& Governing Formulation}
\begin{frame}{Computational Architecture \& Provenance Governance}
  \begin{columns}[T,onlytextwidth]
    \column{0.48\textwidth}
      \kpicard{iitgnavy}{Class [A] Archival Curation}{Harmonized Public Cohorts}
      \vspace{4pt}
      \kpicard{iitgteal}{Class [C] Mechanistic Solvers}{Coupled Conservation Operators}
    \column{0.48\textwidth}
      \begin{block}{Governing Regularized Objective}
        \[
          \mathcal{J}(\theta) = \sum_{i=1}^{N}\left(y_i - f_{\theta}(x_i)\right)^2 + \lambda\|\theta\|_2^2
        \]
        where $\mathcal{J}(\theta)$ denotes total objective loss, $y_i$ denotes archival target, $f_{\theta}(x_i)$ denotes model estimate, and $\lambda$ denotes ridge penalty.
      \end{block}
  \end{columns}
\end{frame}

\section{Quantitative Benchmark Verification}
\begin{frame}{Cross-Validated Quantitative Benchmark Matrix}
  \centering
  \begin{tabular}{lccc}
    \toprule
    \textbf{Computational Pipeline} & \textbf{AUROC} & \textbf{RMSE} & \textbf{ECE} \\
    \midrule
    Uncoupled Linear Baseline   & 0.812 & 0.514 & 0.046 \\
    Coupled Mechanistic Solver  & \textbf{0.928} & \textbf{0.336} & \textbf{0.021} \\
    \bottomrule
  \end{tabular}
  \vspace{6pt}
  \begin{block}{Key Takeaway}
    Coupled mechanistic constraints reduce calibration error across out-of-fold benchmark partitions with zero vertical frame overflow.
  \end{block}
\end{frame}

\end{document}
"""

BEAMER_SOAS = BEAMER_PREAMBLE + r"""
\title[State-of-the-Art Seminar · Sem 5 (0 Results)]{State-of-the-Art Seminar Presentation}
\subtitle{Systematic Literature Synthesis, Critical Evidence Gaps \& Prospective Doctoral Roadmap}
\author{Your Name}
\institute{Indian Institute of Technology Guwahati}
\date{Semester 5 (July -- November 2026)}

\begin{document}
\color{docink}

\begin{frame}
  \titlepage
\end{frame}

\begin{frame}{State-of-the-Art Seminar Structure (Zero Doctoral Results)}
  \tableofcontents
\end{frame}

\section{Systematic Literature Audit \& Critical Gaps}
\begin{frame}{Taxonomy of Published Literature \& Methodological Bottlenecks}
  \begin{columns}[T,onlytextwidth]
    \column{0.48\textwidth}
      \kpicard{iitgcrimson}{Gap I: Validation Leakage}{Feature Selection Inside Full Cohort}
      \vspace{4pt}
      \kpicard{iitgnavy}{Gap II: Uncoupled Modeling}{Isolated Single-Scale Assumptions}
    \column{0.48\textwidth}
      \begin{block}{Scope of Semester 5 Seminar}
        \begin{itemize}
          \item Synthesizes peer-reviewed archival literature and mathematical foundations.
          \item Establishes prospective falsifiable objectives with zero premature outcome claims.
        \end{itemize}
      \end{block}
  \end{columns}
\end{frame}

\section{Prospective Objectives \& Semesters 5--7 Schedule}
\begin{frame}{Prospective Computational Protocol \& Milestone Schedule}
  \centering
  \begin{tabular}{lll}
    \toprule
    \textbf{Window} & \textbf{Deliverable} & \textbf{Milestone Scope} \\
    \midrule
    Sem 5 (Jul--Nov 2026) & SoAS Monograph \& Slides & Literature \& Plan Only \\
    Sem 6 (Jan--Apr 2027) & Annual Progress Report   & Solver Verification \\
    Sem 7 (Jul--Nov 2027) & Synopsis, Thesis \& Viva & Complete Defense \\
    \bottomrule
  \end{tabular}
\end{frame}

\end{document}
"""

BEAMER_MTP = BEAMER_PREAMBLE + r"""
\title[IITG MTP Defense]{Master's Thesis Project Title}
\subtitle{System Architecture, Hybrid Methodology \& Evaluation Plan}
\author{[Candidate Name] (\texttt{[Roll No.]}) \quad\textbar\quad Supervisor: [Prof.\ Supervisor Name]}
\institute{Indian Institute of Technology Guwahati}
\date{November 2026}

\begin{document}
\color{docink}

\begin{frame}
  \titlepage
\end{frame}

\begin{frame}{MTP Defense Agenda}
  \tableofcontents
\end{frame}

\section{Problem Context \& Objectives}
\begin{frame}{Motivation, Advisory Gap \& Specific Objectives}
  \begin{columns}[T,onlytextwidth]
    \column{0.48\textwidth}
      \kpicard{iitgnavy}{Problem Statement}{Localized Decision-Support Gap}
      \vspace{4pt}
      \kpicard{iitgteal}{Target Deliverable}{Explainable Low-Bandwidth Platform}
    \column{0.48\textwidth}
      \begin{block}{Core MTP Objectives}
        \begin{itemize}
          \item Digitise baseline field survey and domain knowledge base.
          \item Combine hard domain rules with interpretable ML ranking.
          \item Evaluate accuracy, SUS usability, and pilot usefulness.
        \end{itemize}
      \end{block}
  \end{columns}
\end{frame}

\section{System Architecture \& Evaluation}
\begin{frame}{Pre-Registered MTP Evaluation Targets}
  \centering
  \begin{tabular}{lll}
    \toprule
    \textbf{Dimension} & \textbf{Metric} & \textbf{Target Threshold} \\
    \midrule
    Recommendation Quality & $\mathrm{Precision}@5$ / $\mathrm{nDCG}@5$ & $\ge 0.75$ / $\ge 0.80$ \\
    Interface Usability    & System Usability Scale (SUS) & $\ge 75.0$ \\
    Task Completion        & Unaided First-Time Task & $\ge 80.0\%$ \\
    \bottomrule
  \end{tabular}
\end{frame}

\end{document}
"""

LETTER = r"""\documentclass[12pt,a4paper]{letter}
""" + ROYAL_PREAMBLE + r"""
\usepackage[margin=2.5cm]{geometry}
\setstretch{2.0}

\signature{Your Name}
\address{Department \\ Institution \\ City, Country}

\begin{document}
\begin{letter}{Recipient Name \\ Department \\ Institution \\ City}
\opening{Dear Colleague,}

Please find enclosed our computational manuscript prepared in twelve-point Times typography with Royal Academic Ink formatting and double-spaced line geometry.

\closing{Sincerely,}
\end{letter}
\end{document}
"""

POSTER = r"""\documentclass[12pt]{article}
\usepackage[utf8]{inputenc}
\usepackage[T1]{fontenc}
\usepackage{mathptmx}
\usepackage{amsmath,amssymb}
\usepackage{graphicx}
\usepackage{booktabs}
\usepackage{array}
\usepackage{multicol}
\usepackage{tikz}
\usepackage{xcolor}
\usepackage[paperwidth=1189mm,paperheight=841mm,margin=18mm]{geometry}
\pagestyle{empty}

\definecolor{iitgnavy}{RGB}{27,54,93}
\definecolor{docink}{RGB}{24,49,83}
\definecolor{iitgcrimson}{RGB}{138,36,56}
\definecolor{iitgteal}{RGB}{13,116,104}
\definecolor{iitggold}{RGB}{184,124,24}
\definecolor{softbg}{RGB}{240,245,252}
\definecolor{borderblue}{RGB}{43,76,126}

\color{docink}
\makeatletter
\let\default@color\current@color
\makeatother
\DeclareMathSizes{12}{24}{24}{24}
\DeclareMathSizes{24}{24}{24}{24}
\DeclareMathSizes{26}{26}{24}{24}
\DeclareMathSizes{28}{28}{24}{24}
\DeclareMathSizes{32}{32}{26}{24}
\DeclareMathSizes{34}{34}{26}{24}
\DeclareMathSizes{54}{54}{34}{28}
\setlength{\columnsep}{16mm}
\setlength{\parindent}{0pt}

\newcommand{\posterfont}[2]{\fontsize{#1}{#2}\selectfont}
\newcommand{\posterbox}[3]{%
  \vspace{6mm}%
  \noindent\begin{tikzpicture}
    \node[
      draw=borderblue,
      line width=1.4mm,
      fill=softbg,
      rounded corners=5mm,
      inner sep=9mm,
      text width=\linewidth-21mm
    ] {%
      {\posterfont{34}{42}\bfseries\textcolor{#1}{#2}\par}%
      \vspace{3mm}{\color{#1}\hrule height 1.1mm}\vspace{5mm}%
      {\posterfont{26}{35}\color{docink}#3\par}%
    };
  \end{tikzpicture}\par
}

\begin{document}

% ==================== ROYAL OXFORD NAVY A0 HEADER BANNER ====================
\noindent\begin{tikzpicture}
  \node[
    fill=iitgnavy,
    draw=iitggold,
    line width=2.2mm,
    rounded corners=6mm,
    inner sep=12mm,
    text width=\textwidth-28mm
  ] {%
    \centering
    {\posterfont{54}{66}\bfseries\textcolor{white}{A0 International Conference Poster Title}\par}
    \vspace{5mm}
    {\posterfont{32}{40}\textcolor{softbg}{First Author\textsuperscript{1} and Corresponding Author\textsuperscript{2,*}}\par}
    \vspace{3mm}
    {\posterfont{26}{34}\textcolor{white}{\textsuperscript{1}Department of Biosciences and Bioengineering \quad\textbar\quad \textsuperscript{2,*}Department of Chemical Engineering, Indian Institute of Technology Guwahati}\par}
  };
\end{tikzpicture}

\vspace{8mm}

\begin{multicols}{3}

\posterbox{iitgnavy}{1. Computational Motivation}{%
  Multi-scale biomedical modeling integrates archival clinical cohorts with deterministic physical conservation laws. Every typography span on this A0 landscape canvas maintains $\ge 24\,\text{pt}$ legibility in Royal Academic Ink with zero pure-black strokes.
}

\posterbox{iitgteal}{2. Mathematical Formulation}{%
  The regularized objective functional is defined as:
  \[
    \mathcal{L}(\theta) = \sum_{i=1}^{N} \left( y_i - f_{\theta}(x_i) \right)^2 + \lambda \|\theta\|_2^2
  \]
  where $\mathcal{L}(\theta)$ denotes total regularized loss, $y_i$ denotes observed archival outcome, $f_{\theta}(x_i)$ denotes model prediction, and $\lambda$ denotes ridge penalty weight.
}

\columnbreak

\posterbox{iitgcrimson}{3. Multi-Cohort Architecture}{%
  \begin{itemize}
    \item \textbf{Class [A] Archival Curation:} Harmonized public repositories with reproducible preprocessing seeds.
    \item \textbf{Class [C] Deterministic Solvers:} Coupled finite-element and mechanistic differential operators.
    \item \textbf{Class [S] Calibrated Simulation:} Out-of-fold uncertainty quantification and sensitivity analysis.
  \end{itemize}
}

\posterbox{iitgnavy}{4. Quantitative Benchmark Results}{%
  \vspace{2mm}
  \centering
  {\posterfont{25}{33}%
  \begin{tabular}{lccc}
    \toprule
    \textbf{Model Architecture} & \textbf{AUROC} & \textbf{RMSE} & \textbf{ECE} \\
    \midrule
    Linear Baseline      & 0.812 & 0.514 & 0.046 \\
    Mechanistic Coupled  & \textbf{0.928} & \textbf{0.336} & \textbf{0.021} \\
    \bottomrule
  \end{tabular}}
  \par\vspace{3mm}
  Coupled parameterization improves discrimination while halving calibration error across validation folds.
}

\columnbreak

\posterbox{iitgteal}{5. Sensitivity \& Ablation Verification}{%
  Leave-one-cohort-out verification confirms stable parameter identifiability across demographic and assay perturbations without non-computational drift.
}

\posterbox{iitgcrimson}{6. Conclusions \& Reproducibility}{%
  \begin{itemize}
    \item End-to-end deterministic computational pipeline verified on archival benchmarks.
    \item Complete open-source parameter tables and solver scripts archived for peer verification.
  \end{itemize}
  \vspace{3mm}
  {\posterfont{24}{32}\textbf{Correspondence:} \textcolor{iitgnavy}{author@iitg.ac.in}}
}

\end{multicols}

\end{document}
"""

BLANK = r"""\documentclass[12pt,a4paper]{article}
""" + ROYAL_PREAMBLE + r"""
\usepackage[margin=2.5cm]{geometry}
\setstretch{2.0}

\begin{document}

Start writing your twelve-point Royal Academic manuscript here.

\end{document}
"""


def _build_oes_capstone_template(
    code: str,
    main_title: str,
    track_example: str,
    contract_summary: str,
    kpi_eq: str,
    kpi_legend: str,
    cite_key: str,
) -> str:
    """Build 14pt Royal Academic IITG OES Capstone student report template for TeXPad."""
    return (
        r"""\documentclass[12pt,a4paper]{article}

\usepackage[T1]{fontenc}
\usepackage[utf8]{inputenc}
\usepackage{mathptmx}
\DeclareFontFamily{OMX}{ztmcm}{}\DeclareFontShape{OMX}{ztmcm}{m}{n}{<-> cmex10}{}
\renewcommand{\rmdefault}{ptm}
\renewcommand{\sfdefault}{ptm}
\renewcommand{\ttdefault}{ptm}

\makeatletter
\renewcommand\normalsize{%
  \@setfontsize\normalsize{14pt}{18pt}%
  \abovedisplayskip 12\p@ \@plus3\p@ \@minus4\p@
  \abovedisplayshortskip 6\p@ \@plus3\p@
  \belowdisplayshortskip 7\p@ \@plus3.5\p@ \@minus3\p@
  \belowdisplayskip \abovedisplayskip
  \let\@listi\@listI}
\normalsize
\renewcommand\large{\@setfontsize\large{16pt}{20pt}}
\renewcommand\Large{\@setfontsize\Large{18pt}{23pt}}
\renewcommand\LARGE{\@setfontsize\LARGE{21pt}{27pt}}
\renewcommand\huge{\@setfontsize\huge{24pt}{30pt}}
\renewcommand\Huge{\@setfontsize\Huge{26pt}{33pt}}
\DeclareMathSizes{16}{16}{12.5}{12.5}
\DeclareMathSizes{14}{14}{12.5}{12.5}
\DeclareMathSizes{12.5}{12.5}{12.5}{12.5}
\makeatother
\setlength{\emergencystretch}{3em}

\newcommand{\tblfont}{\fontsize{12.5pt}{15.5pt}\selectfont}
\newcommand{\hdrfont}{\fontsize{12.2pt}{15.0pt}\selectfont}
\RequirePackage{setspace}
\newcommand{\capspacing}{\setstretch{1.56}%
\setlength{\normalbaselineskip}{28pt}%
\setbox\strutbox=\hbox{\vrule height .7\normalbaselineskip depth .3\normalbaselineskip width 0pt}}

\usepackage[margin=0.75in,headheight=28pt]{geometry}
\usepackage{xcolor}
\usepackage{colortbl}
\usepackage{graphicx}
\usepackage{array}
\usepackage{tabularx}
\usepackage{amsmath,amssymb}
\usepackage{titlesec}
\usepackage{fancyhdr}
\usepackage{caption}
\usepackage[colorlinks=true,linkcolor=iitgnavy,citecolor=iitgteal,urlcolor=iitgnavy]{hyperref}

\definecolor{iitgnavy}{HTML}{1B365D}
\definecolor{docink}{HTML}{183153}
\definecolor{iitgcrimson}{HTML}{8A2438}
\definecolor{iitgteal}{HTML}{0D7468}
\definecolor{softgray}{HTML}{4A5D75}

\color{docink}
\arrayrulecolor{iitgnavy}
\setlength{\arrayrulewidth}{0.6pt}
\renewcommand{\arraystretch}{1.22}
\setlength{\parskip}{6pt}
\setlength{\parindent}{0pt}

\titleformat{\section}{\Large\bfseries\upshape\color{iitgnavy}}{\thesection.}{0.5em}{}[\vspace{2pt}{\color{iitgnavy}\titlerule[0.8pt]}]
\titleformat{\subsection}{\large\bfseries\upshape\color{iitgcrimson}}{\thesubsection}{0.5em}{}

\captionsetup[table]{font=normalsize,labelfont={bf,color=iitgnavy},textfont={bf,color=docink},labelsep=colon,justification=raggedright,singlelinecheck=false,skip=6pt}
\captionsetup[figure]{font=normalsize,labelfont={bf,color=iitgnavy},textfont={bf,color=docink},labelsep=colon,justification=raggedright,singlelinecheck=false,skip=6pt}

\pagestyle{fancy}
\fancyhf{}
\fancyhead[L]{\hdrfont\color{softgray}\textbf{IITG OES Capstone Report} $\cdot$ """
        + code
        + r"""}
\fancyhead[R]{\hdrfont\color{softgray}Phase I--III Student Deliverable}
\fancyfoot[L]{\hdrfont\color{softgray}Department of Biosciences and Bioengineering, IIT Guwahati}
\fancyfoot[R]{\hdrfont\color{iitgnavy}\textbf{Page \thepage}}

\newcolumntype{L}[1]{>{\raggedright\arraybackslash}p{#1}}
\newcolumntype{Y}{>{\raggedright\arraybackslash}X}

\begin{document}

\begin{titlepage}
\thispagestyle{empty}
\begin{center}
\vspace*{0.5cm}
{\large\bfseries\color{iitgcrimson}INDIAN INSTITUTE OF TECHNOLOGY GUWAHATI \\ OUTREACH EDUCATION AND SKILLING (OES) CAPSTONE REPORT}\\[0.55cm]
{\color{iitgnavy}\rule{\textwidth}{1.5pt}}\\[0.35cm]
{\LARGE\bfseries\color{iitgnavy}"""
        + main_title
        + r"""\\[0.2cm] --- Phase I: <Student Track \& Deliverable Title>}\\[0.35cm]
{\color{iitgnavy}\rule{\textwidth}{1.5pt}}\\[0.75cm]
{\Large\bfseries\color{iitgnavy}<Student Full Name> (Roll No.\ <2303501XXXX>)}\\[0.25cm]
{\normalsize\color{docink}Assigned Component: """
        + track_example
        + r"""\\IITG Email: \texttt{<student>@op.iitg.ac.in} $\cdot$ Git Branch: \texttt{<track-branch>}}\\[0.55cm]
{\normalsize\color{docink}\textbf{Capstone Code:} """
        + code
        + r""" $\cdot$ \textbf{Credit Structure:} 12 Credits per Phase (36 Credits Total)}\\
{\normalsize\color{docink}\textbf{Mentor:} Arpan~Nishu (Doctoral Research Scholar, Dept.\ of Biosciences and Bioengineering, \texttt{n.arpan@iitg.ac.in})}\\
\vfill
{\normalsize\color{softgray}Academic Governance Alignment: OES Capstone Guidelines (3 Trimesters, Phase I--III)}
\end{center}
\end{titlepage}

\clearpage
\normalsize
\capspacing

\section*{Abstract}
\addcontentsline{toc}{section}{Abstract}
This Capstone Phase report documents the design, implementation, and quantitative evaluation of <Track Name> within the """
        + code
        + r""" multi-agent architecture. """
        + contract_summary
        + r""" All engineering metrics trace directly to versioned test suites and offline verification logs without fabricated claims.

\noindent\textbf{Index Terms:} Artificial Intelligence; Machine Learning; Multi-Agent Systems; Reproducibility; Verification.

\clearpage
\normalsize
\capspacing

\section{Phase Continuity and Assigned Architecture}\label{sec:continuity}
In compliance with IIT Guwahati Outreach Education and Skilling (OES) Capstone guidelines, the main project title remains invariant across Phase I, Phase II, and Phase III submissions. Any continuing Phase II or Phase III report explicitly cites the preceding phase submission (`"""
        + code
        + r""" Phase I Report, Roll No.\ <2303501XXXX>, 2026`) and summarizes incremental gains over prior baselines \cite{"""
        + cite_key
        + r"""}.

Table~\ref{tab:track_contract} specifies the versioned interface boundaries, Phase I--III 12-credit deliverables, and deterministic test thresholds for this student module.

\begin{table}[htbp]
\centering
\caption{Assigned student track contract, phase progression, and measurable verification milestones.}
\label{tab:track_contract}
{\tblfont
\begin{tabularx}{\textwidth}{|L{3.0cm}|L{4.8cm}|Y|}
\hline
\rowcolor{iitgnavy}\textcolor{white}{\textbf{Stage / Metric}} & \textcolor{white}{\textbf{Scope \& Deliverable}} & \textcolor{white}{\textbf{Verification Target}} \\ \hline\hline
\textbf{Phase I (12 Cr)} & Shared schema alignment, deterministic contract module, and unit tests. & Zero contract errors; all starter \texttt{pytest} assertions passing. \\ \hline
\textbf{Phase II (12 Cr)} & End-to-end track pipeline integration, hyperparameter ablations, and failure logs. & Target threshold achieved on seeded pilot and regression suite. \\ \hline
\textbf{Phase III (12 Cr)} & Full cohort system integration, adversarial robustness, and reproducible artifacts. & Complete multi-agent evaluation with reproducible audit hashes. \\ \hline
\end{tabularx}}
\end{table}
\normalsize\capspacing

\section{Formal Mathematical Formulation and Track KPI}\label{sec:math}
To ensure transparent quantitative evaluation aligned with peer-reviewed scientific standards \cite{"""
        + cite_key
        + r"""}, primary component performance obeys Eq.~(\ref{eq:track_kpi}).
"""
        + kpi_eq
        + r"""
"""
        + kpi_legend
        + r"""

\section{Data Safety, AI vs.\ ML Distinction, and Verification Results}\label{sec:gov}
This component distinguishes symbolic Artificial Intelligence (AI) rule guards (Pydantic interface contracts and deterministic linters) from statistical Machine Learning (ML $\subset$ AI) estimators. All datasets remain segregated across archival training splits, held-out test cohorts, and synthetic stress-test corruption sets under strict provenance hashing. Summary empirical runs and error logs are recorded directly from automated pytest suites into version-controlled CSV reports before submission.

\section*{List of Abbreviations}
\addcontentsline{toc}{section}{List of Abbreviations}
\begin{table}[htbp]
\centering
\caption{Alphabetical list of technical abbreviations used in this capstone report.}
\label{tab:abbrev_oes}
{\tblfont
\begin{tabularx}{\textwidth}{|L{3.0cm}|Y|L{3.0cm}|Y|}
\hline
\rowcolor{iitgnavy}\textcolor{white}{\textbf{Abbrev.}} & \textcolor{white}{\textbf{Full Expansion}} & \textcolor{white}{\textbf{Abbrev.}} & \textcolor{white}{\textbf{Full Expansion}} \\ \hline\hline
\textbf{AI} & Artificial Intelligence & \textbf{ML} & Machine Learning \\ \hline
\textbf{CSV} & Comma-Separated Values & \textbf{OES} & Outreach Education and Skilling \\ \hline
\textbf{JSON} & JavaScript Object Notation & \textbf{RAG} & Retrieval-Augmented Generation \\ \hline
\end{tabularx}}
\end{table}
\normalsize\capspacing
Table~\ref{tab:abbrev_oes} expands every technical abbreviation referenced in the prose.

\begin{thebibliography}{1}
\normalsize\capspacing
\bibitem{lewis2020rag} P.~Lewis, E.~Perez, A.~Piktus, et~al., ``Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks,'' \textit{Advances in Neural Information Processing Systems (NeurIPS)}, 2020.
\end{thebibliography}

\end{document}
"""
    )


OES_CAPSTONE_CP00015_MAIN = _build_oes_capstone_template(
    code="CP00015",
    main_title="Building an AI That Cannot Lie: A Self-Verifying Multi-Agent System for Scientific Literature",
    track_example="Track A1/A2/B1/B2/C1/C2/D1/D2/D3",
    contract_summary="Each JSON record passes Pydantic v2 schema validation and context-isolated verifier deletion rules before entering the immutable survivor ledger.",
    kpi_eq="\\begin{equation}\\label{eq:track_kpi}\n\\mathrm{FR} = \\frac{|\\{c \\in \\mathcal{C}_{\\mathrm{out}} : \\mathrm{verdict}(c) \\neq \\mathrm{SUPPORTED}\\}|}{|\\mathcal{C}_{\\mathrm{out}}|}, \\qquad \\text{target: } \\mathrm{FR} = 0.0\\%.\n\\end{equation}",
    kpi_legend="Here $\\mathrm{FR}$ denotes the system fabrication rate, $\\mathcal{C}_{\\mathrm{out}}$ denotes surviving claim fields emitted by the Synthesizer, and $\\mathrm{verdict}(c)$ denotes the independent Verifier ruling.",
    cite_key="lewis2020rag",
)

OES_CAPSTONE_CP00019_MAIN = _build_oes_capstone_template(
    code="CP00019",
    main_title="Autonomous Scientific Discovery and Protocol Synthesis: An Agentic Graph-RAG Framework for Self-Driving Laboratories",
    track_example="Track A1/A2/B/C1/C2/D",
    contract_summary="Knowledge-graph subgraphs, constrained hypotheses, security clearances, and static Python AST bio-linters verify Opentrons liquid-handling safety prior to simulation.",
    kpi_eq="\\begin{equation}\\label{eq:track_kpi}\n\\mathrm{SSR} = \\frac{1}{N} \\sum_{i=1}^{N} \\mathbb{I}\\bigl(\\mathrm{AST\\_Pass}(P_{i}) \\;\\wedge\\; \\mathrm{Envelope\\_Safe}(P_{i})\\bigr).\n\\end{equation}",
    kpi_legend="Here $\\mathrm{SSR}$ denotes static safety compilation rate over $N$ synthesized protocols $P_{i}$, combining abstract syntax tree hygiene $\\mathrm{AST\\_Pass}$ with physical pipette/deck bounds $\\mathrm{Envelope\\_Safe}$.",
    cite_key="lewis2020rag",
)


def get(name):
    """Return dict of relative path -> content for a template name."""
    if name == "oes_capstone_cp00015":
        return {"main.tex": OES_CAPSTONE_CP00015_MAIN, "references.bib": BIB, "figures/.keep": ""}
    if name == "oes_capstone_cp00019":
        return {"main.tex": OES_CAPSTONE_CP00019_MAIN, "references.bib": BIB, "figures/.keep": ""}
    if name == "paper":
        return {"main.tex": PAPER_MAIN, "references.bib": BIB, "figures/.keep": ""}
    if name == "soas":
        return {
            "main.tex": SOAS_MAIN,
            "references.bib": BIB,
            "chapters/introduction.tex": CH % ("Introduction", "intro", "problem motivation and scope"),
            "chapters/literature.tex": CH % ("State-of-the-Art Literature Review", "lit", "systematic literature synthesis and critical evidence gaps"),
            "chapters/objectives.tex": CH % ("Prospective Research Objectives", "obj", "falsifiable prospective computational objectives"),
            "chapters/methods.tex": CH % ("Proposed Computational Methodology", "methods", "prospective mathematical and algorithmic protocol"),
            "chapters/timeline.tex": "\\chapter{Doctoral Execution Timeline}\n\\label{ch:timeline}\n\nProspective milestones across Semesters 5 through 7 are scheduled in this chapter.\n",
            "figures/.keep": "",
        }
    if name == "apr":
        return {
            "main.tex": APR_MAIN,
            "references.bib": BIB,
            "chapters/introduction.tex": CH % ("Introduction and Approved Objectives", "intro", "doctoral objectives and computational scope"),
            "chapters/methods.tex": CH % ("Computational Methodology", "methods", "deterministic solver and validation architecture"),
            "chapters/progress.tex": CH % ("Semester 6 Computational Progress", "progress", "verified computational milestones and benchmark evaluations"),
            "chapters/timeline.tex": "\\chapter{Plan of Work Towards Synopsis and Thesis}\n\\label{ch:timeline}\n\nRemaining Semester 6 and Semester 7 milestones are detailed in this chapter.\n",
            "figures/.keep": "",
        }
    if name == "synopsis":
        return {
            "main.tex": SYNOPSIS_MAIN,
            "references.bib": BIB,
            "chapters/introduction.tex": CH % ("Introduction and Research Objectives", "intro", "problem formulation and four-stratum scope"),
            "chapters/methods.tex": CH % ("Unified Computational Architecture", "methods", "multi-scale modeling and archival verification methodology"),
            "chapters/contributions.tex": CH % ("Summary of Major Contributions", "contrib", "synthesized doctoral contributions and publications"),
            "figures/.keep": "",
        }
    if name == "thesis":
        return {
            "main.tex": THESIS_MAIN,
            "references.bib": BIB,
            "chapters/introduction.tex": CH % ("Introduction", "intro", "introduction and problem formulation"),
            "chapters/literature.tex": CH % ("Review of Literature", "lit", "computational literature synthesis"),
            "chapters/methods.tex": CH % ("Computational Methodology", "methods", "deterministic modeling methodology"),
            "chapters/appendix.tex": "\\chapter{Supplementary Derivations}\n\\label{ch:appendix}\n\nSupplementary numerical derivations are documented in this appendix.\n",
            "figures/.keep": "",
        }
    if name == "mtp":
        return {
            "main.tex": MTP_MAIN,
            "config/mtp_metadata.tex": MTP_METADATA,
            "references.bib": BIB,
            "chapters/introduction.tex": CH % ("Introduction", "intro", "background, problem statement, and MTP objectives"),
            "chapters/literature.tex": CH % ("Literature Review", "lit", "related systems and research gap synthesis"),
            "chapters/design.tex": CH % ("System Design", "design", "layered architecture, data model, and algorithms"),
            "chapters/evaluation.tex": CH % ("Methodology and Evaluation", "eval", "sampling strategy, metrics, and timeline"),
            "figures/.keep": "",
        }
    if name == "beamer_mtp":
        return {"main.tex": BEAMER_MTP}
    if name == "beamer_soas":
        return {"main.tex": BEAMER_SOAS}
    if name == "beamer":
        return {"main.tex": BEAMER}
    if name == "letter":
        return {"main.tex": LETTER}
    if name == "poster":
        return {"main.tex": POSTER}
    if name == "blank":
        return {"main.tex": BLANK}
    return {"main.tex": ARTICLE}


LIST = [
    {"id": "oes_capstone_cp00015", "name": "IITG OES Capstone Report — CP00015 Student Template (14pt Royal Academic)"},
    {"id": "oes_capstone_cp00019", "name": "IITG OES Capstone Report — CP00019 Student Template (14pt Royal Academic)"},
    {"id": "mtp", "name": "Master's Thesis Project — MTP Report (12pt IITG Template)"},
    {"id": "beamer_mtp", "name": "MTP Defense Slides (16:9, 12pt Royal Academic)"},
    {"id": "thesis", "name": "Doctoral Thesis (12pt Unified IITG SoAS Template)"},
    {"id": "soas", "name": "SoAS Seminar Report (12pt IITG Template · Zero Results)"},
    {"id": "apr", "name": "Annual Progress Report — APR (12pt Unified SoAS Template)"},
    {"id": "synopsis", "name": "Ph.D. Thesis Synopsis (12pt Unified SoAS Template)"},
    {"id": "beamer_soas", "name": "SoAS Seminar Slides (16:9, 12pt · Zero Results)"},
    {"id": "beamer", "name": "Beamer Presentation (16:9, 12pt Royal Academic)"},
    {"id": "paper", "name": "Journal Paper + Bibliography (12pt)"},
    {"id": "poster", "name": "Conference Poster (A0 Landscape, ≥24pt)"},
    {"id": "article", "name": "Article (12pt Royal Academic)"},
    {"id": "letter", "name": "Academic Letter (12pt)"},
    {"id": "blank", "name": "Minimal Starter (12pt)"},
]
