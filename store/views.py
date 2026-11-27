import difflib
import re
import unicodedata

from django.shortcuts import render, get_object_or_404, redirect
from django.core.paginator import Paginator
from django.db.models import Q
from django.contrib import messages

from .models import Product, ReviewRating, ProductGallery, ComputerProduct, SoftwareProduct, PeripheralProduct
from category.models import Category
from cart.models import CartItem
from cart.views import _cart_id
from .forms import ReviewForm
from orders.models import OrderProduct


from django.contrib.admin.views.decorators import staff_member_required
from django.shortcuts import render
from .models import Product, ReviewRating
from django.db.models import Count, Avg


PAGE_SIZE = 9


def store(request, category_slug=None):
    categories = None
    products = None

    if category_slug:
        categories = get_object_or_404(Category, slug=category_slug)
        products = Product.objects.filter(category=categories, is_available=True)
    else:
        products = Product.objects.all().filter(is_available=True).order_by('id')
    
   
    
    # Filter by price range
    min_price = request.GET.get('min_price')
    max_price = request.GET.get('max_price')
    if min_price and max_price:
        products = products.filter(price__gte=min_price, price__lte=max_price)
    
    # Pagination
    paginator = Paginator(products, PAGE_SIZE)
    page = request.GET.get('page')
    paged_products = paginator.get_page(page)
    product_count = products.count()
    
    context = {
        'products': paged_products,
        'product_count': product_count,
        
        'min_price': min_price,
        'max_price': max_price,
    }
    return render(request, 'store/store.html', context)





from django.shortcuts import get_object_or_404, render
from .models import Product, ReviewRating

def product_detail(request, category_slug, product_slug):
    product = get_object_or_404(
        Product.objects.select_related(
            'computerproduct',
            'softwareproduct',
            'peripheralproduct',
            'upsproduct',
            'networkingproduct',
            'securitycameraproduct'
        ).prefetch_related('gallery_images'),
        category__slug=category_slug,
        slug=product_slug,
        is_available=True
    )
    
    # Get reviews
    reviews = ReviewRating.objects.filter(product=product, status=True)
    
    # Get related products (same category, excluding current product)
    related_products = Product.objects.filter(
        category=product.category,
        is_available=True
    ).exclude(id=product.id).select_related('category')[:6]
    
    context = {
        'single_product': product,
        'product_gallery': product.gallery_images.all(),  
        'reviews': reviews,
        'related_products': related_products,
    }
    
    return render(request, 'store/product_detail.html', context)


SEARCH_FIELDS = ('product_name', 'short_description', 'description', 'tags', 'slug')


def _normalise_search_text(value):
    """Lowercase, strip accents/punctuation, and collapse whitespace."""
    text = unicodedata.normalize('NFKD', value or '').encode('ascii', 'ignore').decode('ascii')
    return re.sub(r'[^a-z0-9]+', ' ', text.lower()).strip()


def _search_tokens(term):
    return [token for token in re.findall(r'[\w-]+', term or '', re.UNICODE) if len(token) > 1]


def _search_q(term):
    """Match every word of the query, across the useful product fields."""
    tokens = _search_tokens(term)
    if not tokens:
        return Q(product_name__icontains=term) | Q(description__icontains=term)

    combined = Q()
    for token in tokens:
        token_q = Q()
        for field in SEARCH_FIELDS:
            token_q |= Q(**{f'{field}__icontains': token})
        combined &= token_q
    return combined


def _matches_whole_word(token, value):
    """Avoid substring false positives such as "kboard" inside "Blackboard"."""
    return bool(re.search(rf'(?<!\w){re.escape(token)}(?!\w)', value or '', re.IGNORECASE))


def _whole_word_matches(queryset, term):
    """Apply whole-word matching to the cheap database prefilter results."""
    tokens = _search_tokens(term)
    if not tokens:
        return list(queryset)
    return [
        product
        for product in queryset
        if all(
            any(
                _matches_whole_word(token, getattr(product, field) or '')
                for field in SEARCH_FIELDS
            )
            for token in tokens
        )
    ]


def _search_vocabulary():
    """Known words from product names, tags, and categories for typo correction."""
    vocabulary = set()
    rows = Product.objects.filter(is_available=True).values_list(
        'product_name', 'tags', 'category__category_name'
    )
    for name, tags, category_name in rows:
        for value in (name, tags, category_name):
            vocabulary.update(
                token for token in _normalise_search_text(value).split() if len(token) >= 3
            )
    return vocabulary


def _is_subsequence(needle, haystack):
    """True when every letter of needle appears in haystack in order."""
    remaining = iter(haystack)
    return all(character in remaining for character in needle)


def _token_match_score(token, word):
    score = difflib.SequenceMatcher(None, token, word).ratio()
    # "kboard" is a missing-letters typo of "keyboard", not of "board".
    # Boost longer words that contain the typed letters in order.
    if len(word) > len(token) and _is_subsequence(token, word):
        score += 0.15
    return score


def _close_token_matches(token, vocabulary, n=1, cutoff=0.72):
    scored = [
        (_token_match_score(token, word), word)
        for word in vocabulary
        if word != token
    ]
    scored = [(score, word) for score, word in scored if score >= cutoff]
    scored.sort(key=lambda item: (item[0], len(item[1])), reverse=True)
    return [word for _, word in scored[:n]]


def _correct_search_term(term, vocabulary):
    """Fix mistyped words using the catalogue's own vocabulary."""
    corrected = []
    changed = False
    for token in _search_tokens(term):
        normalised = _normalise_search_text(token)
        if len(normalised) >= 4:
            matches = _close_token_matches(normalised, vocabulary, n=1, cutoff=0.72)
            if matches:
                corrected.append(matches[0])
                changed = True
                continue
        corrected.append(token)
    return ' '.join(corrected), changed


def _similarity(query, text):
    """Best similarity of the query against a value or one of its word groups."""
    q = _normalise_search_text(query)
    t = _normalise_search_text(text)
    if not q or not t:
        return 0.0
    if q == t or q in t or t in q:
        return 1.0

    best = difflib.SequenceMatcher(None, q, t).ratio()
    q_tokens = q.split()
    t_tokens = t.split()

    for token in t_tokens:
        best = max(best, difflib.SequenceMatcher(None, q, token).ratio())

    # Compare against short word groups too, so "hp pavlion 15" still matches
    # a longer name such as "HP Pavilion 15 Laptop".
    max_window = min(len(t_tokens), max(len(q_tokens) + 2, 3))
    for size in range(1, max_window + 1):
        for start in range(0, len(t_tokens) - size + 1):
            window = ' '.join(t_tokens[start:start + size])
            best = max(best, difflib.SequenceMatcher(None, q, window).ratio())
    return best


def _fuzzy_search(keyword, vocabulary, limit=40):
    """Last-resort closest matches when even the corrected query finds nothing."""
    query = _normalise_search_text(keyword)
    if not query:
        return [], []

    prefixes = {token[:3] for token in query.split() if len(token) >= 3}
    scored = []
    rows = Product.objects.filter(is_available=True).values(
        'id',
        'product_name',
        'short_description',
        'description',
        'tags',
        'category__category_name',
    )
    for row in rows:
        name = row['product_name'] or ''
        description = ' '.join((row['description'] or '').split()[:30])
        extra = ' '.join(
            filter(
                None,
                [
                    row['short_description'],
                    description,
                    row['tags'],
                    row['category__category_name'],
                ],
            )
        )
        # Cheap prefilter: if no query prefix appears anywhere, skip the
        # expensive word-group comparisons entirely.
        if prefixes:
            haystack = _normalise_search_text(f'{name} {extra}')
            if not any(prefix in haystack for prefix in prefixes):
                continue

        score = max(_similarity(query, name), _similarity(query, extra) * 0.85)
        if score >= 0.6:
            scored.append((score, row['id']))

    scored.sort(key=lambda item: item[0], reverse=True)
    ids = [product_id for _, product_id in scored[:limit]]
    by_id = {
        product.id: product
        for product in Product.objects.filter(id__in=ids, is_available=True)
    }
    products = [by_id[product_id] for product_id in ids if product_id in by_id]

    suggestions = []
    for token in _search_tokens(keyword):
        normalised = _normalise_search_text(token)
        if len(normalised) >= 4:
            for word in _close_token_matches(normalised, vocabulary, n=2, cutoff=0.6):
                if word not in suggestions:
                    suggestions.append(word)
    return products, suggestions[:4]


def search(request):
    products = None
    product_count = 0
    keyword = (request.GET.get('keyword') or '').strip()
    corrected_query = None
    fuzzy_used = False
    suggestions = []

    if keyword:
        available = Product.objects.filter(is_available=True)
        matched = _whole_word_matches(
            available.filter(_search_q(keyword)).order_by('-created_date'), keyword
        )
        vocabulary = _search_vocabulary()

        if not matched:
            corrected, changed = _correct_search_term(keyword, vocabulary)
            corrected_matches = (
                _whole_word_matches(
                    available.filter(_search_q(corrected)).order_by('-created_date'), corrected
                )
                if changed else matched
            )
            if changed and corrected_matches:
                matched = corrected_matches
                corrected_query = corrected
            else:
                fuzzy_products, suggestions = _fuzzy_search(keyword, vocabulary)
                matched = fuzzy_products
                fuzzy_used = bool(fuzzy_products)

        product_count = len(matched)
        paginator = Paginator(matched, PAGE_SIZE)
        products = paginator.get_page(request.GET.get('page'))

    context = {
        'products': products,
        'product_count': product_count,
        'keyword': keyword,
        'corrected_query': corrected_query,
        'fuzzy_used': fuzzy_used,
        'suggestions': suggestions,
    }
    return render(request, 'store/store.html', context)



def submit_review(request, product_id):
    url = request.META.get('HTTP_REFERER')
    if request.method == 'POST':
        try:
            reviews = ReviewRating.objects.get(user__id=request.user.id, product__id=product_id)
            form = ReviewForm(request.POST, instance=reviews)
            form.save()
            messages.success(request, 'Thank you! Your review has been updated.')
        except ReviewRating.DoesNotExist:
            form = ReviewForm(request.POST)
            if form.is_valid():
                data = form.save(commit=False)
                data.ip = request.META.get('REMOTE_ADDR')
                data.product_id = product_id
                data.user_id = request.user.id
                data.save()
                messages.success(request, 'Thank you! Your review has been submitted.')
        return redirect(url)
