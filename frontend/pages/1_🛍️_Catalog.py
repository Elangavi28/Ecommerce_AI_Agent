import streamlit as st
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
from api_client import api

st.set_page_config(page_title="Product Catalog", page_icon="🛍️", layout="wide")

if not st.session_state.get("token") or not st.session_state.get("user"):
    st.markdown("""
    <style>
        [data-testid="stSidebar"], 
        [data-testid="stSidebarCollapsedControl"], 
        section[data-testid="stSidebar"] {
            display: none !important;
        }
    </style>
    """, unsafe_allow_html=True)
    st.warning("🔒 Please sign in to view the catalog and add products to your cart.")
    if st.button("Go to Sign In", type="primary"):
        st.switch_page("💬_Chat.py")
    st.stop()

# Custom CSS for consistent card heights, image scaling, and aligned buttons
st.markdown("""
<style>
    /* Global card container styling */
    [data-testid="stVerticalBlockBorderWrapper"] {
        border-radius: 12px;
        transition: transform 0.15s ease, box-shadow 0.15s ease;
    }
    [data-testid="stVerticalBlockBorderWrapper"]:hover {
        box-shadow: 0 6px 16px rgba(0,0,0,0.08);
    }

    /* Fixed image height with contain fit so no product is cropped */
    .catalog-img-container {
        width: 100%;
        height: 185px;
        overflow: hidden;
        border-radius: 8px;
        background-color: #ffffff;
        margin-bottom: 12px;
        display: flex;
        align-items: center;
        justify-content: center;
        padding: 8px;
        box-shadow: inset 0 0 0 1px rgba(0, 0, 0, 0.06);
    }
    .catalog-img-container img {
        max-width: 100%;
        max-height: 100%;
        width: auto;
        height: auto;
        object-fit: contain;
        display: block;
        margin: auto;
        transition: transform 0.2s ease-in-out;
    }
    .catalog-img-container:hover img {
        transform: scale(1.05);
    }

    /* Standardized Title height (2 lines clamp) */
    .catalog-title {
        font-size: 1.05rem;
        font-weight: 600;
        line-height: 1.35;
        height: 2.8rem;
        overflow: hidden;
        display: -webkit-box;
        -webkit-line-clamp: 2;
        -webkit-box-orient: vertical;
        margin-bottom: 8px;
        color: #f1f5f9; /* High-contrast bright text for dark mode */
    }

    /* Badges row with clean spacing and no overlap */
    .catalog-meta {
        display: flex;
        align-items: center;
        justify-content: space-between;
        margin-bottom: 10px;
        gap: 8px;
    }
    .badge-cat {
        background-color: rgba(255, 255, 255, 0.12);
        color: #e2e8f0;
        padding: 3px 8px;
        border-radius: 4px;
        font-weight: 500;
        font-size: 0.8rem;
        border: 1px solid rgba(255, 255, 255, 0.15);
        white-space: nowrap;
        overflow: hidden;
        text-overflow: ellipsis;
        max-width: 60%;
    }
    .badge-sku {
        color: #94a3b8;
        font-family: monospace;
        font-size: 0.75rem;
        white-space: nowrap;
    }

    /* Price and rating block */
    .catalog-price-row {
        display: flex;
        align-items: baseline;
        justify-content: space-between;
        margin-top: 6px;
        margin-bottom: 10px;
    }
    .catalog-price {
        font-size: 1.35rem;
        font-weight: 700;
        color: #4ade80; /* Bright emerald green */
    }
    .catalog-rating {
        font-size: 0.9rem;
        font-weight: 600;
        color: #fbbf24; /* Warm glowing gold */
    }

    .stock-tag {
        font-size: 0.82rem;
        color: #cbd5e1;
        margin-bottom: 12px;
    }
</style>
""", unsafe_allow_html=True)

st.title("🛍️ Product Catalog")
st.caption("Explore verified inventory with live stock levels, specifications, and instant ordering")

# -------------------------------------------------------------
# Filter Toolbar (Aligned in single visual bar)
# -------------------------------------------------------------
with st.container(border=True):
    col_search, col_cat, col_sort, col_price = st.columns([3, 2, 2, 2])

    with col_search:
        search_q = st.text_input("🔍 Search", placeholder="Product name, brand, or SKU...", label_visibility="collapsed")
    with col_cat:
        categories = api.get_categories()
        cat_options = ["All Categories"] + [c["name"] for c in categories]
        selected_cat = st.selectbox("📂 Category", cat_options, label_visibility="collapsed")
    with col_sort:
        sort_option = st.selectbox(
            "Sort",
            ["Featured", "Price: Low to High", "Price: High to Low", "Highest Rated"],
            label_visibility="collapsed"
        )
    with col_price:
        max_price = st.selectbox(
            "Budget",
            ["All Prices", "Under ₹1,000", "Under ₹3,000", "Under ₹5,000", "Under ₹15,000"],
            label_visibility="collapsed"
        )

# Map filters
sort_param = None
if sort_option == "Price: Low to High":
    sort_param = "price_asc"
elif sort_option == "Price: High to Low":
    sort_param = "price_desc"
elif sort_option == "Highest Rated":
    sort_param = "rating_desc"

price_param = None
if max_price == "Under ₹1,000":
    price_param = 1000.0
elif max_price == "Under ₹3,000":
    price_param = 3000.0
elif max_price == "Under ₹5,000":
    price_param = 5000.0
elif max_price == "Under ₹15,000":
    price_param = 15000.0

cat_filter = None if selected_cat == "All Categories" else selected_cat

# Fetch products
products = api.get_products(
    query=search_q if search_q else None,
    category=cat_filter,
    max_price=price_param,
    sort=sort_param,
    limit=24
)

# Header summary bar
col_count, col_active_filters = st.columns([1, 3])
with col_count:
    st.write(f"**{len(products)}** products found")
with col_active_filters:
    filter_tags = []
    if cat_filter:
        filter_tags.append(f"Category: `{cat_filter}`")
    if price_param:
        filter_tags.append(f"Max: `₹{int(price_param):,}`")
    if search_q:
        filter_tags.append(f"Query: `\"{search_q}\"`")
    if filter_tags:
        st.markdown("Filters: " + " · ".join(filter_tags))

st.write("")

# -------------------------------------------------------------
# Aligned 4-Column Responsive Grid
# -------------------------------------------------------------
if not products:
    st.info("No products match your current filters. Try resetting or selecting 'All Categories'.")
else:
    cols_per_row = 4
    for i in range(0, len(products), cols_per_row):
        row_cols = st.columns(cols_per_row)
        for j in range(cols_per_row):
            idx = i + j
            if idx < len(products):
                p = products[idx]
                with row_cols[j]:
                    with st.container(border=True):
                        # 1. Image
                        img_url = p.get("image_url") or "https://images.unsplash.com/photo-1523275335684-37898b6baf30?w=600"
                        st.markdown(
                            f'<div class="catalog-img-container"><img src="{img_url}" alt="{p["name"]}"/></div>',
                            unsafe_allow_html=True
                        )

                        # 2. Category & SKU Meta
                        cat_name = p.get("category_name") or "Store"
                        st.markdown(
                            f'<div class="catalog-meta">'
                            f'<span class="badge-cat">{cat_name}</span>'
                            f'<span class="badge-sku">{p["sku"]}</span>'
                            f'</div>',
                            unsafe_allow_html=True
                        )

                        # 3. Aligned Title (2-line clamped)
                        st.markdown(f'<div class="catalog-title" title="{p["name"]}">{p["name"]}</div>', unsafe_allow_html=True)

                        # 4. Price & Rating Row
                        st.markdown(
                            f'<div class="catalog-price-row">'
                            f'<span class="catalog-price">₹{p["price"]:,.2f}</span>'
                            f'<span class="catalog-rating">⭐ {p.get("rating", 4.5)}</span>'
                            f'</div>',
                            unsafe_allow_html=True
                        )

                        # 5. Stock indicator
                        stock_qty = p.get("stock_qty", 0)
                        if stock_qty > 10:
                            stock_msg = f"🟢 In Stock ({stock_qty})"
                        elif stock_qty > 0:
                            stock_msg = f"🟠 Low Stock: Only {stock_qty} left"
                        else:
                            stock_msg = "🔴 Out of Stock"
                        st.markdown(f'<div class="stock-tag">{stock_msg}</div>', unsafe_allow_html=True)

                        # 6. Aligned Add to Cart Action
                        token = st.session_state.get("token")
                        btn_disabled = stock_qty <= 0
                        if st.button(
                            "Add to Cart",
                            key=f"cat_add_{p['id']}",
                            use_container_width=True,
                            disabled=btn_disabled,
                            type="primary" if stock_qty > 0 else "secondary"
                        ):
                            res = api.add_to_cart(product_id=p["id"], quantity=1, token=token)
                            if res.get("success") or res.get("cart_id") or "items" in res:
                                st.toast(f"✅ Added {p['name']} to cart!", icon="🛒")
                                st.success("Added to cart!")
                                st.rerun()
                            else:
                                err_msg = res.get("error") or res.get("detail") or "Error adding item"
                                st.error(err_msg)
