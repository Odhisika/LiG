from django.db import models
from django.urls import reverse
from django.db.models import Avg, Count
from django.core.validators import MinValueValidator, MaxValueValidator
from decimal import Decimal
from datetime import date
import uuid
from category.models import Category, ComputerTypes, SoftwareTypes
from accounts.models import Account
from accounts.utils.validators import validate_image


def generate_sku():
    return f"SKU-{uuid.uuid4().hex[:8].upper()}"


def default_banner_anchor_date():
    """Week 1 of the banner rotation starts on Monday 30 Nov 2026."""
    return date(2026, 11, 30)


# Base Product Model
class Product(models.Model):
    # Basic Information
    product_name = models.CharField(max_length=500)
    slug = models.SlugField(max_length=500, unique=True)
    description = models.TextField(blank=True)
    short_description = models.CharField(max_length=500, blank=True)  
    
    # Pricing and Inventory
    price = models.DecimalField(max_digits=10, decimal_places=2, validators=[MinValueValidator(Decimal('0.01'))])
    compare_price = models.DecimalField(max_digits=10, decimal_places=2, blank=True, null=True, 
                                       help_text="Original price for discount display")
    cost_price = models.DecimalField(max_digits=10, decimal_places=2, blank=True, null=True,
                                   help_text="Internal cost for profit calculations")
    
    # Inventory Management
    sku = models.CharField(max_length=50, unique=True, help_text="Stock Keeping Unit", default=generate_sku, editable=False)
    barcode = models.CharField(max_length=50, blank=True, null=True, unique=True)
    stock = models.IntegerField(validators=[MinValueValidator(0)])
    low_stock_threshold = models.IntegerField(default=5, validators=[MinValueValidator(0)])
    track_inventory = models.BooleanField(default=True)
    allow_backorders = models.BooleanField(default=False)
    
    # Product Status
    is_available = models.BooleanField(default=True)
    is_featured = models.BooleanField(default=False)
    is_sold = models.BooleanField(default=False)
    requires_shipping = models.BooleanField(default=True)
    is_digital = models.BooleanField(default=False)
    
    # Product Condition
    CONDITION_CHOICES = [
        ('new', 'Fresh in Box'),
        ('slightly_used', 'Slightly Used'),
    ]
    condition = models.CharField(max_length=20, choices=CONDITION_CHOICES, default='new')
    
    # SEO and Marketing
    meta_title = models.CharField(max_length=60, blank=True)
    meta_description = models.CharField(max_length=160, blank=True)
    
    # Organization
    category = models.ForeignKey(Category, on_delete=models.CASCADE)
    tags = models.CharField(max_length=500, blank=True, help_text="Comma-separated tags")
    
    # Physical Properties
    weight = models.DecimalField(max_digits=8, decimal_places=3, blank=True, null=True, 
                                help_text="Weight in kg")
    dimensions_length = models.DecimalField(max_digits=8, decimal_places=2, blank=True, null=True, 
                                          help_text="Length in cm")
    dimensions_width = models.DecimalField(max_digits=8, decimal_places=2, blank=True, null=True,
                                         help_text="Width in cm") 
    dimensions_height = models.DecimalField(max_digits=8, decimal_places=2, blank=True, null=True,
                                          help_text="Height in cm")
    
    # Images
    images = models.ImageField(upload_to='photos/products', blank=True, null=True, validators=[validate_image])

    
    # Timestamps
    created_date = models.DateTimeField(auto_now_add=True)
    modified_date = models.DateTimeField(auto_now=True)
    
    class Meta:
        ordering = ['-created_date']
        verbose_name = 'Base Product (do not use directly)'
        verbose_name_plural = 'Base Products (do not use directly)'
        indexes = [
            models.Index(fields=['sku']),
            models.Index(fields=['is_available', 'stock']),
            models.Index(fields=['category', 'is_available']),
        ]

    def clean(self):
        if self.is_sold and self.is_available:
            from django.core.exceptions import ValidationError
            raise ValidationError("A product cannot be both 'Sold' and 'Available' at the same time.")
        if self.is_sold:
            self.stock = 0
        super().clean()

    def get_url(self):
        return reverse('product_detail', args=[self.category.slug, self.slug])

    def __str__(self):
        return self.product_name

    def is_in_stock(self):
        if self.is_sold:
            return False
        if not self.track_inventory:
            return True
        return self.stock > 0 or self.allow_backorders

    def is_low_stock(self):
        return self.track_inventory and self.stock <= self.low_stock_threshold

    def get_discount_percentage(self):
        if self.compare_price and self.compare_price > self.price:
            return round(((self.compare_price - self.price) / self.compare_price) * 100)
        return 0

    def average_review(self):
        reviews = ReviewRating.objects.filter(product=self, status=True).aggregate(average=Avg('rating'))
        return round(float(reviews['average']), 1) if reviews['average'] else 0

    def count_review(self):
        reviews = ReviewRating.objects.filter(product=self, status=True).aggregate(count=Count('id'))
        return int(reviews['count']) if reviews['count'] else 0

    @property
    def primary_image_url(self):
        if self.images:
            return self.images.url
        first_gallery = self.gallery_images.filter(is_active=True).first()
        if first_gallery:
            return first_gallery.image.url
        return '/static/images/default-product.jpg'

    def get_primary_image_url(self):
        return self.primary_image_url

    @property
    def primary_image_width(self):
        if self.images:
            try:
                return self.images.width
            except Exception:
                return None
        first_gallery = self.gallery_images.filter(is_active=True).first()
        if first_gallery:
            try:
                return first_gallery.image.width
            except Exception:
                return None
        return None

    @property
    def primary_image_height(self):
        if self.images:
            try:
                return self.images.height
            except Exception:
                return None
        first_gallery = self.gallery_images.filter(is_active=True).first()
        if first_gallery:
            try:
                return first_gallery.image.height
            except Exception:
                return None
        return None


# Brand Model (normalized)
class Brand(models.Model):
    name = models.CharField(max_length=100, unique=True)
    slug = models.SlugField(max_length=100, unique=True)
    logo = models.ImageField(upload_to='photos/brands', blank=True, null=True, validators=[validate_image])
    description = models.TextField(blank=True)
    website = models.URLField(blank=True)
    is_active = models.BooleanField(default=True)

    # Product group flags — control which admin forms show this brand
    for_computers   = models.BooleanField(default=False, verbose_name='Computers / Laptops / Desktops')
    for_networking  = models.BooleanField(default=False, verbose_name='Networking (Switches, Routers, APs)')
    for_security    = models.BooleanField(default=False, verbose_name='Security / CCTV Cameras')
    for_peripherals = models.BooleanField(default=False, verbose_name='Peripherals & Accessories')
    for_software    = models.BooleanField(default=False, verbose_name='Software')
    for_ups         = models.BooleanField(default=False, verbose_name='UPS (Uninterruptible Power Supplies)')

    def __str__(self):
        return self.name

    class Meta:
        ordering = ['name']


# Specifications Model (flexible key-value pairs)
class ProductSpecification(models.Model):
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name='specifications')
    name = models.CharField(max_length=100)  # e.g., "Processor", "RAM", "Screen Size"
    value = models.CharField(max_length=200)  # e.g., "Intel i7", "16GB", "15.6 inches"
    group = models.CharField(max_length=50, blank=True)  # e.g., "Performance", "Display", "Connectivity"
    order = models.PositiveIntegerField(default=0)
    
    class Meta:
        ordering = ['group', 'order', 'name']
        unique_together = ['product', 'name']
    
    def __str__(self):
        return f"{self.product.product_name} - {self.name}: {self.value}"


# Model for Computers (Laptops, Desktops, etc.)
class ComputerProduct(Product):
    PROCESSOR_BRANDS = [
        ('intel', 'Intel'),
        ('amd', 'AMD'),
        ('apple', 'Apple Silicon'),
        ('other', 'Other'),
    ]
    
    STORAGE_TYPES = [
        ('hdd', 'HDD'),
        ('ssd', 'SSD'),
        ('hybrid', 'Hybrid'),
        ('emmc', 'eMMC'),
    ]
    
    brand = models.ForeignKey(Brand, on_delete=models.CASCADE)
    model_number = models.CharField(max_length=100, blank=True)
    
    # Processor
    processor_brand = models.CharField(max_length=20, choices=PROCESSOR_BRANDS, blank=True)
    processor_model = models.CharField(max_length=100, blank=True)
    processor_generation = models.CharField(max_length=50, blank=True)
    processor_cores = models.PositiveIntegerField(blank=True, null=True)
    processor_speed = models.CharField(max_length=50, blank=True)  # e.g., "2.4GHz"
    
    # Memory and Storage
    ram_size = models.PositiveIntegerField(blank=True, null=True, help_text="RAM in GB")
    ram_type = models.CharField(max_length=20, blank=True)  # DDR4, DDR5, etc.
    ram_expandable = models.BooleanField(default=False)
    max_ram = models.PositiveIntegerField(blank=True, null=True, help_text="Maximum RAM in GB")
    
    storage_capacity = models.PositiveIntegerField(blank=True, null=True, help_text="Storage in GB")
    storage_type = models.CharField(max_length=20, choices=STORAGE_TYPES, blank=True)
    additional_storage_slots = models.PositiveIntegerField(default=0)
    
    # Graphics
    gpu_brand = models.CharField(max_length=50, blank=True)  # NVIDIA, AMD, Intel
    gpu_model = models.CharField(max_length=100, blank=True)
    gpu_memory = models.PositiveIntegerField(blank=True, null=True, help_text="GPU memory in GB")
    
    # Display
    screen_size = models.DecimalField(max_digits=4, decimal_places=1, blank=True, null=True)
    screen_resolution = models.CharField(max_length=50, blank=True)  # 1920x1080, 4K, etc.
    screen_type = models.CharField(max_length=50, blank=True)  # LCD, OLED, etc.
    refresh_rate = models.PositiveIntegerField(blank=True, null=True, help_text="Hz")
    touchscreen = models.BooleanField(default=False)
    
    # System
    computer_type = models.ForeignKey(ComputerTypes, on_delete=models.SET_NULL, blank=True, null=True)
    operating_system = models.CharField(max_length=100, blank=True, default='Windows 10')
    
    # Features
    wifi_standard = models.CharField(max_length=20, blank=True)  # Wi-Fi 6, etc.
    bluetooth_version = models.CharField(max_length=10, blank=True)
    webcam = models.BooleanField(default=False)
    fingerprint_reader = models.BooleanField(default=False)
    backlit_keyboard = models.BooleanField(default=False)
    
    # Physical
    battery_life = models.CharField(max_length=50, blank=True)  # "Up to 10 hours"
    color = models.CharField(max_length=50, blank=True)
    
    # Warranty and Support
    warranty_period = models.CharField(max_length=50, blank=True)
    
    def __str__(self):
        return f"{self.brand.name} {self.product_name}"

    class Meta:
        verbose_name = 'Computer Product'
        verbose_name_plural = 'Computer Products'


# Model for Software
class SoftwareProduct(Product):
    LICENSE_TYPES = [
        ('one_time', 'One-time Purchase'),
        ('subscription_monthly', 'Monthly Subscription'),
        ('subscription_yearly', 'Yearly Subscription'),
        ('freemium', 'Freemium'),
        ('open_source', 'Open Source'),
    ]
    
    PLATFORMS = [
        ('windows', 'Windows'),
        ('macos', 'macOS'),
        ('linux', 'Linux'),
        ('web', 'Web Browser'),
        ('mobile', 'Mobile'),
        ('cross_platform', 'Cross Platform'),
    ]
    
    software_category = models.ForeignKey(
        SoftwareTypes,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        verbose_name='Software Type',
        help_text='Select the category this software belongs to (e.g. Antivirus, Office Suite).'
    )
    version = models.CharField(max_length=50)
    license_type = models.CharField(max_length=30, choices=LICENSE_TYPES)
    platforms = models.CharField(max_length=200, help_text="Comma-separated platform list", default='web')
    system_requirements = models.TextField(blank=True)
    
    # Digital delivery
    download_link = models.URLField(blank=True, null=True)
    license_key = models.CharField(max_length=200, blank=True)
    installation_guide = models.URLField(blank=True, null=True)
    
    # Subscription details
    subscription_duration = models.PositiveIntegerField(blank=True, null=True, 
                                                       help_text="Duration in months")
    max_devices = models.PositiveIntegerField(blank=True, null=True)
    
    # Developer/Publisher
    developer = models.CharField(max_length=100, blank=True)
    publisher = models.CharField(max_length=100, blank=True)
    
    def __str__(self):
        category_name = self.software_category.software_type if self.software_category else 'Software'
        return f"{category_name} - {self.product_name} ({self.version})"

    class Meta:
        verbose_name = 'Software Product'
        verbose_name_plural = 'Software Products'


# Model for Peripherals
class PeripheralProduct(Product):
    CONNECTIVITY_TYPES = [
        ('wired_usb', 'Wired USB'),
        ('wired_usbc', 'Wired USB-C'),
        ('wireless_2.4ghz', 'Wireless 2.4GHz'),
        ('bluetooth', 'Bluetooth'),
        ('wifi', 'Wi-Fi'),
        ('thunderbolt', 'Thunderbolt'),
        ('hdmi', 'HDMI'),
        ('displayport', 'DisplayPort'),
    ]
    
    brand = models.ForeignKey(Brand, on_delete=models.CASCADE)
    model_number = models.CharField(max_length=100, blank=True)
    connectivity = models.CharField(max_length=30, choices=CONNECTIVITY_TYPES, blank=True, default='wired_usb')
    compatibility = models.TextField(help_text="Compatible devices/systems")
    
    # Common peripheral specs
    color = models.CharField(max_length=50, blank=True)
    material = models.CharField(max_length=100, blank=True)
    
    # Warranty
    warranty_period = models.CharField(max_length=100, blank=True)
    warranty_type = models.CharField(max_length=100, blank=True)  # Limited, Full, etc.
    
    # Power
    battery_required = models.BooleanField(default=False)
    battery_type = models.CharField(max_length=50, blank=True)
    battery_life = models.CharField(max_length=100, blank=True)
    power_consumption = models.CharField(max_length=50, blank=True)
    
    def __str__(self):
        return f"{self.brand.name} {self.product_name}"

    class Meta:
        verbose_name = 'Peripheral Product'
        verbose_name_plural = 'Peripheral Products'


# Model for Networking Products (Switches, Routers & Modems)
class NetworkingProduct(Product):
    DEVICE_TYPES = [
        ('switch_unmanaged', 'Unmanaged Switch'),
        ('switch_managed', 'Managed Switch'),
        ('switch_poe', 'PoE Switch'),
        ('router', 'Router'),
        ('modem', 'Modem'),
        ('modem_router', 'Modem/Router Combo'),
        ('access_point', 'Access Point'),
    ]

    WIFI_STANDARDS = [
        ('none', 'No Wi-Fi / Wired Only'),
        ('wifi4', 'Wi-Fi 4 (802.11n)'),
        ('wifi5', 'Wi-Fi 5 (802.11ac)'),
        ('wifi6', 'Wi-Fi 6 (802.11ax)'),
        ('wifi6e', 'Wi-Fi 6E'),
    ]

    brand = models.ForeignKey(Brand, on_delete=models.CASCADE)
    model_number = models.CharField(max_length=100, blank=True)
    device_type = models.CharField(max_length=30, choices=DEVICE_TYPES)

    # Ports & Connectivity
    total_ports = models.PositiveIntegerField(blank=True, null=True, help_text="Total number of ports")
    uplink_ports = models.PositiveIntegerField(blank=True, null=True)
    poe_support = models.BooleanField(default=False, verbose_name="PoE Support")
    poe_budget_watts = models.PositiveIntegerField(blank=True, null=True, help_text="Total PoE budget in Watts")

    # Speed & Performance
    switching_capacity = models.CharField(max_length=50, blank=True, help_text="e.g. 16 Gbps")
    max_speed = models.CharField(max_length=50, blank=True, help_text="e.g. 1 Gbps, 10 Gbps")
    wifi_standard = models.CharField(max_length=20, choices=WIFI_STANDARDS, default='none')
    wifi_speed = models.CharField(max_length=50, blank=True, help_text="e.g. AX3000, AC1200")
    dual_band = models.BooleanField(default=False)

    # WAN / Modem
    wan_ports = models.PositiveIntegerField(blank=True, null=True)
    dsl_type = models.CharField(max_length=50, blank=True, help_text="e.g. ADSL2+, VDSL2, Fibre")

    # Management
    managed = models.BooleanField(default=False)
    vlan_support = models.BooleanField(default=False)
    rack_mountable = models.BooleanField(default=False)

    # Warranty
    warranty_period = models.CharField(max_length=50, blank=True)

    def __str__(self):
        return f"{self.brand.name} {self.product_name}"

    class Meta:
        verbose_name = 'Networking Product'
        verbose_name_plural = 'Networking Products'


# Model for UPS Products
class UPSProduct(Product):
    UPS_TYPES = [
        ('standby', 'Standby (Offline)'),
        ('line_interactive', 'Line Interactive'),
        ('online_double', 'Online Double Conversion'),
    ]

    OUTPUT_TYPES = [
        ('simulated_sine', 'Simulated Sine Wave'),
        ('pure_sine', 'Pure Sine Wave'),
    ]

    FORM_FACTORS = [
        ('tower', 'Tower'),
        ('rack', 'Rack Mount'),
        ('rack_tower', 'Rack / Tower Convertible'),
    ]

    brand = models.ForeignKey(Brand, on_delete=models.CASCADE, help_text="Note: Only brands marked as 'For UPS' will appear here.")
    model_number = models.CharField(max_length=100, blank=True)

    # Power Ratings
    capacity_va = models.PositiveIntegerField(help_text="Capacity in VA (Volt-Amperes)")
    capacity_watts = models.PositiveIntegerField(blank=True, null=True, help_text="Capacity in Watts")

    # UPS Classification
    ups_type = models.CharField(max_length=30, choices=UPS_TYPES, default='line_interactive')
    output_type = models.CharField(max_length=20, choices=OUTPUT_TYPES, default='simulated_sine')
    form_factor = models.CharField(max_length=20, choices=FORM_FACTORS, default='tower')

    # Battery
    battery_type = models.CharField(max_length=50, blank=True, help_text="e.g. Sealed Lead Acid, Lithium-ion")
    number_of_batteries = models.PositiveIntegerField(blank=True, null=True)
    replaceable_battery = models.BooleanField(default=True)
    runtime_half_load = models.CharField(max_length=50, blank=True, help_text="Runtime at 50% load, e.g. 15 min")
    runtime_full_load = models.CharField(max_length=50, blank=True, help_text="Runtime at 100% load, e.g. 5 min")

    # Connectivity & Outlets
    num_outlets = models.PositiveIntegerField(blank=True, null=True, help_text="Total number of outlets")
    num_battery_backup_outlets = models.PositiveIntegerField(blank=True, null=True, help_text="Outlets with battery backup")
    num_surge_only_outlets = models.PositiveIntegerField(blank=True, null=True, help_text="Surge-only outlets")
    usb_port = models.BooleanField(default=False, verbose_name="USB Monitoring Port")
    network_manageable = models.BooleanField(default=False, help_text="SNMP / network management card")

    # Protection
    surge_protection_joules = models.PositiveIntegerField(blank=True, null=True, help_text="Surge protection rating in Joules")
    avr = models.BooleanField(default=False, verbose_name="Automatic Voltage Regulation (AVR)")

    # Display & Alerts
    lcd_display = models.BooleanField(default=False)
    audible_alarm = models.BooleanField(default=True)

    # Warranty
    warranty_period = models.CharField(max_length=50, blank=True)

    def __str__(self):
        return f"{self.brand.name} {self.product_name}"

    class Meta:
        verbose_name = 'UPS Product'
        verbose_name_plural = 'UPS Products'


# Model for Security Cameras & Systems
class SecurityCameraProduct(Product):
    CAMERA_TYPES = [
        ('ip_camera', 'IP / Network Camera'),
        ('ptz_camera', 'PTZ Camera'),
        ('dome_camera', 'Dome Camera'),
        ('bullet_camera', 'Bullet Camera'),
        ('fisheye_camera', 'Fisheye Camera'),
        ('doorbell_camera', 'Video Doorbell'),
        ('nvr', 'NVR (Network Video Recorder)'),
        ('dvr', 'DVR (Digital Video Recorder)'),
        ('cctv_kit', 'Complete CCTV Kit'),
    ]

    RESOLUTION_CHOICES = [
        ('720p', '720p HD'),
        ('1080p', '1080p Full HD'),
        ('2mp', '2MP'),
        ('4mp', '4MP'),
        ('5mp', '5MP'),
        ('4k', '4K Ultra HD'),
        ('8mp', '8MP'),
    ]

    STORAGE_TYPES = [
        ('sd_card', 'SD Card'),
        ('cloud', 'Cloud Storage'),
        ('hdd_nvr', 'HDD via NVR/DVR'),
        ('local_nas', 'NAS'),
    ]

    brand = models.ForeignKey(Brand, on_delete=models.CASCADE)
    model_number = models.CharField(max_length=100, blank=True)
    camera_type = models.CharField(max_length=30, choices=CAMERA_TYPES)
    resolution = models.CharField(max_length=20, choices=RESOLUTION_CHOICES, blank=True)

    # Vision
    night_vision = models.BooleanField(default=False)
    night_vision_range = models.PositiveIntegerField(blank=True, null=True, help_text="Night vision range in metres")
    wide_angle = models.CharField(max_length=20, blank=True, help_text="e.g. 120°, 180°")

    # Connectivity
    connectivity = models.CharField(max_length=50, blank=True, help_text="e.g. Wired PoE, Wi-Fi, 4G")
    poe_powered = models.BooleanField(default=False, verbose_name="PoE Powered")

    # Storage
    storage_type = models.CharField(max_length=20, choices=STORAGE_TYPES, blank=True)
    max_sd_card_gb = models.PositiveIntegerField(blank=True, null=True, help_text="Max SD card size in GB")

    # Kit Details (for NVR/DVR kits)
    number_of_cameras = models.PositiveIntegerField(blank=True, null=True, help_text="Cameras included in kit")
    hdd_included_tb = models.DecimalField(max_digits=4, decimal_places=1, blank=True, null=True,
                                          help_text="HDD included (TB)")
    channels = models.PositiveIntegerField(blank=True, null=True, help_text="Number of channels (NVR/DVR)")

    # Smart Features
    motion_detection = models.BooleanField(default=False)
    two_way_audio = models.BooleanField(default=False)
    weatherproof = models.BooleanField(default=False)
    weatherproof_rating = models.CharField(max_length=20, blank=True, help_text="e.g. IP67")
    ai_detection = models.BooleanField(default=False, verbose_name="AI/Smart Detection")

    # Warranty
    warranty_period = models.CharField(max_length=50, blank=True)

    def __str__(self):
        return f"{self.brand.name} {self.product_name}"

    class Meta:
        verbose_name = 'Security Camera / CCTV'
        verbose_name_plural = 'Security Cameras & CCTV'


# Enhanced Review and Rating System
class ReviewRating(models.Model):
    RATING_CHOICES = [(i, i) for i in range(1, 6)]
    
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name='reviews')
    user = models.ForeignKey(Account, on_delete=models.CASCADE)
    subject = models.CharField(max_length=100, blank=True)
    review = models.TextField(max_length=1000, blank=True)
    rating = models.IntegerField(choices=RATING_CHOICES, validators=[MinValueValidator(1), MaxValueValidator(5)])
    
    # Helpful votes
    helpful_count = models.PositiveIntegerField(default=0)
    
    # Verification
    verified_purchase = models.BooleanField(default=False)
    
    # Moderation
    status = models.BooleanField(default=True)
    moderated_by = models.ForeignKey(Account, on_delete=models.SET_NULL, null=True, blank=True, 
                                   related_name='moderated_reviews')
    
    # Metadata
    ip = models.GenericIPAddressField(blank=True, null=True)
    user_agent = models.TextField(blank=True)
    
    # Timestamps
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ['product', 'user']  # One review per user per product
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.product.product_name} - {self.rating}/5 by {self.user.username}"


# Review Helpfulness Votes
class ReviewHelpful(models.Model):
    review = models.ForeignKey(ReviewRating, on_delete=models.CASCADE)
    user = models.ForeignKey(Account, on_delete=models.CASCADE)
    is_helpful = models.BooleanField()  # True for helpful, False for not helpful
    created_at = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        unique_together = ['review', 'user']


# Enhanced Product Gallery
class ProductGallery(models.Model):
    IMAGE_TYPES = [
        ('main', 'Main Product Image'),
        ('gallery', 'Gallery Image'),
        ('thumbnail', 'Thumbnail'),
        ('zoom', 'Zoom Image'),
        ('lifestyle', 'Lifestyle Image'),
    ]
    
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name='gallery_images')
    image = models.ImageField(upload_to='store/products', max_length=255, validators=[validate_image])
    alt_text = models.CharField(max_length=255, blank=True)
    image_type = models.CharField(max_length=20, choices=IMAGE_TYPES, default='gallery')
    order = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)
    
    class Meta:
        ordering = ['order', 'id']
        verbose_name = 'Product Image'
        verbose_name_plural = 'Product Images'

    def __str__(self):
        return f"{self.product.product_name} - {self.image_type}"


# Product Variants (for products with multiple options like color, size, etc.)
class ProductVariant(models.Model):
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name='variants')
    sku = models.CharField(max_length=50, unique=True)
    
    # Variant-specific pricing and inventory
    price = models.DecimalField(max_digits=10, decimal_places=2, blank=True, null=True)
    compare_price = models.DecimalField(max_digits=10, decimal_places=2, blank=True, null=True)
    stock = models.IntegerField(default=0)
    
    # Variant attributes (stored as JSON or separate model)
    attributes = models.JSONField(default=dict, help_text="e.g., {'color': 'red', 'size': 'large'}")
    
    # Images specific to this variant
    image = models.ImageField(upload_to='store/variants', blank=True, null=True, validators=[validate_image])
    
    # Status
    is_active = models.BooleanField(default=True)
    
    def __str__(self):
        attrs = ', '.join([f"{k}: {v}" for k, v in self.attributes.items()])
        return f"{self.product.product_name} ({attrs})"
    
    def get_price(self):
        return self.price if self.price else self.product.price


# Product Categories Enhancement (if you want to improve your existing Category model)
class ProductTag(models.Model):
    name = models.CharField(max_length=50, unique=True)

    slug = models.SlugField(max_length=50, unique=True)
    color = models.CharField(max_length=7, blank=True, help_text="Hex color code")
    
    def __str__(self):
        return self.name


# Many-to-many relationship for tags
class ProductTagRelation(models.Model):
    product = models.ForeignKey(Product, on_delete=models.CASCADE)
    tag = models.ForeignKey(ProductTag, on_delete=models.CASCADE)
    
    class Meta:
        unique_together = ['product', 'tag']


class HomeBanner(models.Model):
    """A hero banner belonging to one weekly set ("batch") of banners."""

    SLIDE_CHOICES = [
        (1, 'Slide 1'),
        (2, 'Slide 2'),
        (3, 'Slide 3'),
        (4, 'Slide 4'),
    ]

    batch = models.PositiveIntegerField(
        default=1,
        help_text="Weekly set this banner belongs to. Only one set is displayed on the home page at a time.",
    )
    slide_number = models.IntegerField(
        choices=SLIDE_CHOICES,
        help_text="Position of the banner within its weekly set.",
    )

    # Text Content
    title_main = models.CharField(max_length=200, help_text="Main heading text")
    title_highlight = models.CharField(max_length=200, blank=True, help_text="Highlighted part of heading")
    description = models.TextField(max_length=500)

    # Button
    button_text = models.CharField(max_length=50, default="Explore Solutions")
    button_link = models.CharField(max_length=200, default="/store/", help_text="Can be relative like /store/ or absolute like https://...")

    # Background Image
    background_image = models.ImageField(upload_to='photos/banners/', validators=[validate_image])

    # Status
    is_active = models.BooleanField(default=True, help_text="Uncheck to hide this banner. Hidden banners are skipped during rotation.")

    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'Home Banner'
        verbose_name_plural = 'Home Banners'
        ordering = ['batch', 'slide_number']
        constraints = [
            models.UniqueConstraint(
                fields=['batch', 'slide_number'],
                name='unique_banner_per_batch_slide',
            ),
        ]

    def __str__(self):
        return f"Set {self.batch} · Slide {self.slide_number}: {self.title_main}"


class BannerRotationSettings(models.Model):
    """Singleton controlling how weekly home banner sets rotate."""

    anchor_date = models.DateField(
        default=default_banner_anchor_date,
        help_text="Start date of set 1. Sets advance from this date every N days.",
    )
    days_per_batch = models.PositiveIntegerField(
        default=7,
        validators=[MinValueValidator(1)],
        help_text="Number of days each set stays live (7 = one week).",
    )
    rotation_enabled = models.BooleanField(
        default=True,
        help_text="Uncheck to pause automatic rotation and show set 1 (or a forced set below).",
    )
    batch_override = models.PositiveIntegerField(
        null=True,
        blank=True,
        help_text="Force one set to stay live and pause automatic rotation. Leave blank for normal rotation.",
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'Banner Rotation Settings'
        verbose_name_plural = 'Banner Rotation Settings'

    def __str__(self):
        return 'Home banner rotation settings'


