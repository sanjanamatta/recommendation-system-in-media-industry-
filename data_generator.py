import os
import django
import random
from datetime import datetime, timedelta
from faker import Faker

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'recommendation_system.settings')
django.setup()

from accounts.models import User, UserPreference
from content.models import Category, Content
from interactions.models import Interaction

fake = Faker()

# Categories
categories_data = [
    'Technology', 'Sports', 'Entertainment', 'Politics', 
    'Business', 'Health', 'Science', 'Travel', 'Food', 'Fashion'
]

# Generate categories
print("Creating categories...")
for cat_name in categories_data:
    Category.objects.get_or_create(name=cat_name, defaults={'description': fake.text(max_nb_chars=200)})

categories = list(Category.objects.all())

# Generate users
print("Creating users...")
for i in range(50):
    username = f"user_{i+1}"
    if not User.objects.filter(username=username).exists():
        user = User.objects.create_user(
            username=username,
            email=f"user{i+1}@example.com",
            password="password123",
            role='user',
            location=fake.city(),
            interests=random.sample(categories_data, k=random.randint(2, 5))
        )
        UserPreference.objects.create(
            user=user,
            preferred_categories=random.sample(categories_data, k=random.randint(1, 4)),
            language='en'
        )

print(f"Created {User.objects.filter(role='user').count()} users")

# Generate content with shorter titles
print("Creating content...")
content_types = ['news', 'video', 'ad']

# Sample titles for different content types
news_titles = [
    "Breaking News: Major Technology Breakthrough",
    "Latest Updates on Global Economy",
    "Sports Championship Finals Results",
    "New Health Guidelines Released",
    "Political Summit Concludes Successfully",
    "Scientific Discovery Changes Understanding",
    "Travel Industry Shows Strong Recovery",
    "Entertainment Awards Ceremony Highlights",
    "Business Leaders Discuss Future Trends",
    "Fashion Week Showcases New Collections"
]

video_titles = [
    "Tutorial: Getting Started with AI",
    "Top 10 Travel Destinations 2026",
    "Cooking Masterclass: Italian Cuisine",
    "Workout Routine for Beginners",
    "Tech Review: Latest Smartphones",
    "Documentary: Climate Change Impact",
    "Comedy Special: Stand-up Performance",
    "Music Video: New Hit Single",
    "Interview with Industry Expert",
    "Behind the Scenes: Movie Production"
]

ad_titles = [
    "Special Offer: Electronics Sale",
    "New Product Launch Announcement",
    "Limited Time Discount Available",
    "Subscribe and Save Today",
    "Premium Service Trial Offer",
    "Exclusive Deal for Members",
    "Flash Sale: Up to 50% Off",
    "Join Our Loyalty Program",
    "Free Shipping on All Orders",
    "Best Price Guarantee"
]

for i in range(200):
    content_type = random.choice(content_types)
    
    # Select appropriate title based on content type
    if content_type == 'news':
        title = random.choice(news_titles) + f" - Edition {i+1}"
    elif content_type == 'video':
        title = random.choice(video_titles) + f" - Part {i+1}"
    else:
        title = random.choice(ad_titles) + f" - {i+1}"
    
    # Ensure title is not too long
    title = title[:200]
    
    try:
        Content.objects.create(
            title=title,
            content_type=content_type,
            category=random.choice(categories),
            description=fake.paragraph(nb_sentences=3)[:500],  # Limit description length
            content_text=fake.text(max_nb_chars=500),
            tags=fake.words(nb=5),
            is_active=True,
            view_count=random.randint(0, 10000)
        )
    except Exception as e:
        print(f"Error creating content: {e}")
        continue

print(f"Created {Content.objects.count()} content items")

# Generate interactions
print("Creating interactions...")
users = list(User.objects.filter(role='user'))
contents = list(Content.objects.all())
interaction_types = ['view', 'click', 'like', 'dislike', 'share']

if users and contents:
    for _ in range(1000):
        try:
            Interaction.objects.create(
                user=random.choice(users),
                content=random.choice(contents),
                interaction_type=random.choice(interaction_types),
                duration=random.randint(5, 300),
                timestamp=fake.date_time_between(start_date='-30d', end_date='now')
            )
        except Exception as e:
            print(f"Error creating interaction: {e}")
            continue

    print(f"Created {Interaction.objects.count()} interactions")
else:
    print("No users or content available to create interactions")

print("\n" + "="*50)
print("Data generation complete!")
print("="*50)
print(f"Total Users: {User.objects.filter(role='user').count()}")
print(f"Total Categories: {Category.objects.count()}")
print(f"Total Content: {Content.objects.count()}")
print(f"Total Interactions: {Interaction.objects.count()}")
print("="*50)
print("\nYou can now login with:")
print("  Username: user_1 to user_50")
print("  Password: password123")
print("="*50)
