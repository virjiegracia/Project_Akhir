CSS = """
<style>
.block-container {padding-top: 2.2rem; padding-bottom: 2rem; max-width: 1180px;}

[data-testid="stSidebar"] {background-color: #ebebeb; border-right: 2px solid #333333;}
[data-testid="stSidebar"] .judul-sidebar {font-size: 1.75rem; font-weight: 700; color: #262626; margin: 0.1rem 0 1.5rem 0.3rem;}
button[kind^="secondary"], button[data-testid^="stBaseButton-secondary"] {background-color: #ebebeb; border: 1.5px solid #333333; border-radius: 8px; color: #262626;}
button[kind^="secondary"]:hover, button[data-testid^="stBaseButton-secondary"]:hover {background-color: #dddddd; border-color: #333333; color: #262626;}
button[kind^="primary"], button[data-testid^="stBaseButton-primary"] {background-color: #cccccc; border: 1.5px solid #333333; border-radius: 8px; color: #262626;}
button[kind^="primary"]:hover, button[data-testid^="stBaseButton-primary"]:hover {background-color: #bdbdbd; border-color: #333333; color: #262626;}
button[kind^="primary"] p, button[data-testid^="stBaseButton-primary"] p {font-weight: 700; font-size: 1.05rem;}
button:focus:not(:active) {border-color: #333333; color: #262626;}

[data-testid="stSidebar"] .stButton button {justify-content: flex-start; text-align: left; background-color: #ffffff; border: 1.5px solid #9a9a9a; border-radius: 8px; color: #262626; padding: 0.45rem 0.9rem;}
[data-testid="stSidebar"] .stButton button p {font-size: 1rem; font-weight: 400; text-align: left;}
[data-testid="stSidebar"] .stButton button:hover {background-color: #f3f3f3; border-color: #777777; color: #262626;}
[data-testid="stSidebar"] .stButton button[kind="primary"],
[data-testid="stSidebar"] .stButton button[data-testid="stBaseButton-primary"] {background-color: #cccccc; border-color: #9a9a9a; color: #262626;}

div[class*="st-key-chip_"] button {border-radius: 999px; justify-content: flex-start; padding: 0.3rem 0.9rem; min-height: 2.3rem;}
div[class*="st-key-chip_"] button p {font-size: 0.88rem; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;}


div[data-baseweb="input"], div[data-baseweb="textarea"], div[data-baseweb="select"] > div {background-color: #ffffff; border: 1.5px solid #333333; border-radius: 8px;}
div[data-baseweb="input"] input, div[data-baseweb="textarea"] textarea, div[data-baseweb="base-input"] {background-color: #ffffff;}
[data-testid="stFileUploaderDropzone"] {background-color: #ffffff; border: 1.5px dashed #9a9a9a; border-radius: 8px;}
[data-testid="stVerticalBlockBorderWrapper"] {border-color: #333333;}

.judul-halaman {font-size: 2.05rem; font-weight: 700; color: #262626; line-height: 1.25; margin-bottom: 0.25rem;}
.sub-halaman {color: #666666; font-size: 1rem; margin-bottom: 1.1rem;}
.label-bagian {font-weight: 700; font-size: 1.08rem; color: #262626; margin: 0.9rem 0 0.35rem 0;}
.label-jumlah {padding-top: 0.45rem; color: #262626;}
.catatan {color: #777777; font-size: 0.88rem; margin-top: -0.2rem;}
.kosong {color: #777777; font-size: 0.92rem; padding: 0.3rem 0 0.7rem 0;}

.judul-kartu {font-size: 1.3rem; font-weight: 700; color: #262626; line-height: 1.3;}
.meta-kartu {color: #666666; font-size: 0.95rem; margin-top: 0.2rem;}
.kotak-ai {border: 1.5px solid #9a9a9a; border-radius: 8px; background-color: #f5f5f5; padding: 0.55rem 0.85rem; margin-top: 0.6rem;}
.label-ai {font-weight: 700; font-size: 0.9rem; color: #262626;}
.isi-ai {font-size: 0.9rem; color: #555555; margin-top: 0.2rem; line-height: 1.45;}
.isi-ai + .label-ai {margin-top: 0.45rem;}
.catatan-ai {font-size: 0.8rem; color: #888888; font-style: italic; margin-top: 0.4rem;}
.cover-kecil {width: 56px; height: 56px; border: 1.5px solid #333333; background-color: #ebebeb;}
.judul-hasil {font-size: 1.05rem; font-weight: 700; color: #262626; line-height: 1.3;}
.item-antrean {border: 1.5px solid #9a9a9a; border-radius: 8px; padding: 0.3rem 0.7rem; margin-bottom: 0.35rem; font-size: 0.9rem; color: #262626;}
.cover-kosong {width: 100px; height: 100px; border: 1.5px solid #333333; background-color: #ebebeb;}

.teks-tentang {color: #333333; font-size: 1rem; line-height: 1.6;}
</style>
"""
