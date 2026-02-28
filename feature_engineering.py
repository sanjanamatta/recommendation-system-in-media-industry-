import numpy as np
import pandas as pd
from django.core.cache import cache
from collections import defaultdict
import json

class FeatureEngineer:
    """Real-time feature engineering for user and content"""
    
    @staticmethod
    def extract_user_features(user, interactions_qs):
        """Extract user behavior features from recent interactions"""
        
        cache_key = f"user_features_{user.id}"
        cached_features = cache.get(cache_key)
        
        if cached_features:
            return cached_features
        
        # Get recent interactions (last 50)
        recent_interactions = list(interactions_qs[:50])
        
        if not recent_interactions:
            return {
                'avg_duration': 0,
                'click_rate': 0,
                'like_ratio': 0,
                'category_preferences': {},
                'content_type_preferences': {},
                'interaction_count': 0
            }
        
        # Calculate metrics
        total_duration = sum(i.duration for i in recent_interactions)
        avg_duration = total_duration / len(recent_interactions)
        
        interaction_types = [i.interaction_type for i in recent_interactions]
        click_count = interaction_types.count('click')
        like_count = interaction_types.count('like')
        
        click_rate = click_count / len(recent_interactions)
        like_ratio = like_count / len(recent_interactions)
        
        # Category preferences
        category_counts = defaultdict(int)
        content_type_counts = defaultdict(int)
        
        for interaction in recent_interactions:
            if interaction.content.category:
                category_counts[interaction.content.category.name] += 1
            content_type_counts[interaction.content.content_type] += 1
        
        features = {
            'avg_duration': float(avg_duration),
            'click_rate': float(click_rate),
            'like_ratio': float(like_ratio),
            'category_preferences': dict(category_counts),
            'content_type_preferences': dict(content_type_counts),
            'interaction_count': len(recent_interactions)
        }
        
        # Cache for 5 minutes
        cache.set(cache_key, features, 300)
        
        return features
    
    @staticmethod
    def extract_content_features(content):
        """Extract content features for recommendation"""
        
        return {
            'content_type': content.content_type,
            'category': content.category.name if content.category else 'uncategorized',
            'view_count': content.view_count,
            'tags': content.tags,
            'age_days': (content.created_at.date() - content.created_at.date()).days
        }
    
    @staticmethod
    def create_interaction_sequence(user, limit=20):
        """Create sequence of user interactions for sequential models"""
        from interactions.models import Interaction
        
        interactions = Interaction.objects.filter(
            user=user
        ).select_related('content').order_by('-timestamp')[:limit]
        
        sequence = []
        for interaction in interactions:
            sequence.append({
                'content_id': interaction.content.id,
                'content_type': interaction.content.content_type,
                'category': interaction.content.category.name if interaction.content.category else 'none',
                'interaction_type': interaction.interaction_type,
                'duration': interaction.duration,
            })
        
        return sequence
    
    @staticmethod
    def build_user_embedding(user):
        """Build user embedding vector from interactions"""
        from interactions.models import Interaction
        from content.models import Category
        
        # Get all categories
        categories = list(Category.objects.values_list('name', flat=True))
        content_types = ['news', 'video', 'ad']
        
        # Initialize embedding vector
        embedding_size = len(categories) + len(content_types) + 10  # Additional behavioral features
        embedding = np.zeros(embedding_size)
        
        # Get user interactions
        interactions = Interaction.objects.filter(user=user).select_related('content')[:100]
        
        if not interactions:
            return embedding.tolist()
        
        # Category preferences (first N dimensions)
        category_counts = defaultdict(int)
        for interaction in interactions:
            if interaction.content.category:
                category_counts[interaction.content.category.name] += 1
        
        for idx, category in enumerate(categories):
            embedding[idx] = category_counts.get(category, 0)
        
        # Content type preferences
        content_type_counts = defaultdict(int)
        for interaction in interactions:
            content_type_counts[interaction.content.content_type] += 1
        
        offset = len(categories)
        for idx, ctype in enumerate(content_types):
            embedding[offset + idx] = content_type_counts.get(ctype, 0)
        
        # Behavioral features
        offset += len(content_types)
        embedding[offset] = sum(1 for i in interactions if i.interaction_type == 'click')
        embedding[offset + 1] = sum(1 for i in interactions if i.interaction_type == 'like')
        embedding[offset + 2] = sum(1 for i in interactions if i.interaction_type == 'view')
        embedding[offset + 3] = sum(i.duration for i in interactions) / len(interactions)
        
        # Normalize
        norm = np.linalg.norm(embedding)
        if norm > 0:
            embedding = embedding / norm
        
        return embedding.tolist()
