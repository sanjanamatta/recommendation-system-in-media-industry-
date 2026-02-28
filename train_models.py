import os
import sys
import django
import numpy as np
import pandas as pd
import torch
import torch.nn as nn
import torch.optim as optim
from torch.utils.data import Dataset, DataLoader
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import LabelEncoder

# Setup Django
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'recommendation_system.settings')
django.setup()

from content.models import Content, Category
from interactions.models import Interaction
from accounts.models import User
from ml_models.din_model import DINModel
from ml_models.lstm_transformer import LSTMTransformerModel

class RecommendationDataset(Dataset):
    """PyTorch dataset for recommendation training"""
    
    def __init__(self, data, item_encoder, category_encoder, max_seq_length=20):
        self.data = data
        self.item_encoder = item_encoder
        self.category_encoder = category_encoder
        self.max_seq_length = max_seq_length
    
    def __len__(self):
        return len(self.data)
    
    def __getitem__(self, idx):
        row = self.data.iloc[idx]
        
        # Encode candidate item
        candidate_item = self.item_encoder.transform([row['content_id']])[0]
        candidate_category = self.category_encoder.transform([row['category']])[0]
        
        # Get history
        history_items = row['history_items'][:self.max_seq_length]
        history_categories = row['history_categories'][:self.max_seq_length]
        
        # Encode history items and categories
        encoded_history_items = []
        encoded_history_categories = []
        
        for item_id in history_items:
            try:
                encoded_item = self.item_encoder.transform([item_id])[0]
                encoded_history_items.append(encoded_item)
            except:
                encoded_history_items.append(0)
        
        for category_name in history_categories:
            try:
                encoded_cat = self.category_encoder.transform([category_name])[0]
                encoded_history_categories.append(encoded_cat)
            except:
                encoded_history_categories.append(0)
        
        # Pad sequences
        history_length = len(encoded_history_items)
        
        if history_length < self.max_seq_length:
            encoded_history_items += [0] * (self.max_seq_length - history_length)
            encoded_history_categories += [0] * (self.max_seq_length - history_length)
        
        # User features
        user_features = np.array(row['user_features'], dtype=np.float32)
        
        # Label - FIXED: Use float32
        label = np.float32(row['label'])
        
        return {
            'candidate_item': candidate_item,
            'candidate_category': candidate_category,
            'history_items': np.array(encoded_history_items, dtype=np.int64),
            'history_categories': np.array(encoded_history_categories, dtype=np.int64),
            'history_length': history_length,
            'user_features': user_features,
            'label': label
        }


def prepare_training_data():
    """Prepare training data from database"""
    
    print("Preparing training data...")
    
    # Get all users with interactions
    users = User.objects.filter(role='user', interactions__isnull=False).distinct()
    
    training_samples = []
    
    for user in users:
        print(f"Processing user: {user.username}")
        
        # Get user interactions ordered by time
        interactions = list(
            Interaction.objects.filter(user=user)
            .select_related('content', 'content__category')
            .order_by('timestamp')
        )
        
        if len(interactions) < 5:
            continue
        
        # Create sequences
        for i in range(5, min(len(interactions), 50)):
            # History (previous interactions)
            history = interactions[:i]
            
            # Target (current interaction)
            target = interactions[i]
            
            # Create positive sample
            history_items = [item.content.id for item in history[-20:]]
            history_categories = [
                item.content.category.name if item.content.category else 'none'
                for item in history[-20:]
            ]
            
            # Simple user features
            user_features = [
                len(history),
                sum(1 for item in history if item.interaction_type == 'click'),
                sum(1 for item in history if item.interaction_type == 'like'),
                sum(item.duration for item in history) / len(history) if history else 0,
                0, 0, 0, 0, 0, 0
            ]
            
            positive_sample = {
                'user_id': user.id,
                'content_id': target.content.id,
                'category': target.content.category.name if target.content.category else 'none',
                'history_items': history_items,
                'history_categories': history_categories,
                'user_features': user_features,
                'label': 1
            }
            
            training_samples.append(positive_sample)
            
            # Create negative samples
            interacted_ids = set(item.content.id for item in interactions)
            non_interacted = list(Content.objects.exclude(id__in=interacted_ids).order_by('?')[:2])
            
            for neg_content in non_interacted:
                negative_sample = {
                    'user_id': user.id,
                    'content_id': neg_content.id,
                    'category': neg_content.category.name if neg_content.category else 'none',
                    'history_items': history_items,
                    'history_categories': history_categories,
                    'user_features': user_features,
                    'label': 0
                }
                
                training_samples.append(negative_sample)
    
    if not training_samples:
        return None
    
    df = pd.DataFrame(training_samples)
    
    print(f"\nCreated {len(df)} training samples")
    print(f"Positive samples: {(df['label'] == 1).sum()}")
    print(f"Negative samples: {(df['label'] == 0).sum()}")
    
    return df


def train_din_model(data_df, epochs=10, batch_size=32):
    """Train DIN model"""
    
    print("\n" + "="*60)
    print("Training DIN Model")
    print("="*60)
    
    # Collect all unique items and categories
    all_items = set()
    all_categories = set()
    
    for idx, row in data_df.iterrows():
        all_items.add(row['content_id'])
        all_categories.add(row['category'])
        all_items.update(row['history_items'])
        all_categories.update(row['history_categories'])
    
    # Convert to lists and add padding
    all_items = list(all_items) + [0]
    all_categories = list(all_categories) + ['padding']
    
    # Encode items and categories
    item_encoder = LabelEncoder()
    category_encoder = LabelEncoder()
    
    item_encoder.fit(all_items)
    category_encoder.fit(all_categories)
    
    print(f"Total unique items: {len(all_items)}")
    print(f"Total unique categories: {len(all_categories)}")
    
    # Split data
    train_df, val_df = train_test_split(data_df, test_size=0.2, random_state=42, stratify=data_df['label'])
    
    print(f"Training samples: {len(train_df)}")
    print(f"Validation samples: {len(val_df)}")
    
    # Create datasets
    train_dataset = RecommendationDataset(train_df.reset_index(drop=True), item_encoder, category_encoder)
    val_dataset = RecommendationDataset(val_df.reset_index(drop=True), item_encoder, category_encoder)
    
    train_loader = DataLoader(train_dataset, batch_size=batch_size, shuffle=True, num_workers=0)
    val_loader = DataLoader(val_dataset, batch_size=batch_size, num_workers=0)
    
    # Initialize model
    device = torch.device('cuda' if torch.cuda.is_available() else 'cpu')
    print(f"Using device: {device}")
    
    model = DINModel(
        n_items=len(item_encoder.classes_),
        n_categories=len(category_encoder.classes_),
        embedding_dim=32
    ).to(device)
    
    print(f"Model parameters: {sum(p.numel() for p in model.parameters()):,}")
    
    criterion = nn.BCELoss()
    optimizer = optim.Adam(model.parameters(), lr=0.001)
    
    # Training loop
    best_val_loss = float('inf')
    
    print("\nStarting training...")
    print("-" * 60)
    
    for epoch in range(epochs):
        # Training
        model.train()
        train_loss = 0.0
        train_batches = 0
        
        for batch in train_loader:
            candidate_items = batch['candidate_item'].to(device)
            candidate_categories = batch['candidate_category'].to(device)
            history_items = batch['history_items'].to(device)
            history_categories = batch['history_categories'].to(device)
            history_length = batch['history_length'].to(device)
            user_features = batch['user_features'].to(device)
            labels = batch['label'].unsqueeze(1).to(device)  # Already float32 from dataset
            
            optimizer.zero_grad()
            
            outputs = model(
                candidate_items, candidate_categories,
                history_items, history_categories,
                history_length, user_features
            )
            
            loss = criterion(outputs, labels)
            loss.backward()
            optimizer.step()
            
            train_loss += loss.item()
            train_batches += 1
        
        # Validation
        model.eval()
        val_loss = 0.0
        correct = 0
        total = 0
        val_batches = 0
        
        with torch.no_grad():
            for batch in val_loader:
                candidate_items = batch['candidate_item'].to(device)
                candidate_categories = batch['candidate_category'].to(device)
                history_items = batch['history_items'].to(device)
                history_categories = batch['history_categories'].to(device)
                history_length = batch['history_length'].to(device)
                user_features = batch['user_features'].to(device)
                labels = batch['label'].unsqueeze(1).to(device)  # Already float32 from dataset
                
                outputs = model(
                    candidate_items, candidate_categories,
                    history_items, history_categories,
                    history_length, user_features
                )
                
                loss = criterion(outputs, labels)
                val_loss += loss.item()
                
                predicted = (outputs > 0.5).float()
                correct += (predicted == labels).sum().item()
                total += labels.size(0)
                val_batches += 1
        
        avg_train_loss = train_loss / train_batches
        avg_val_loss = val_loss / val_batches
        accuracy = correct / total
        
        print(f"Epoch {epoch+1:2d}/{epochs} | Train Loss: {avg_train_loss:.4f} | Val Loss: {avg_val_loss:.4f} | Accuracy: {accuracy:.4f}")
        
        # Save best model
        if avg_val_loss < best_val_loss:
            best_val_loss = avg_val_loss
            
            os.makedirs('ml_models/saved_models', exist_ok=True)
            
            checkpoint = {
                'model_state_dict': model.state_dict(),
                'n_items': len(item_encoder.classes_),
                'n_categories': len(category_encoder.classes_),
                'embedding_dim': 32,
                'item_mapping': dict(zip(item_encoder.classes_, range(len(item_encoder.classes_)))),
                'category_mapping': dict(zip(category_encoder.classes_, range(len(category_encoder.classes_)))),
                'best_val_loss': best_val_loss,
                'accuracy': accuracy
            }
            
            torch.save(checkpoint, 'ml_models/saved_models/din_model_best.pth')
            print(f"         → Model saved! (Best Val Loss: {best_val_loss:.4f})")
    
    print("-" * 60)
    print("✅ DIN Training Completed!")
    print(f"Best Validation Loss: {best_val_loss:.4f}")
    print("="*60)
    
    return model


if __name__ == '__main__':
    print("="*60)
    print("ML Model Training Pipeline")
    print("="*60)
    
    # Prepare data
    training_data = prepare_training_data()
    
    if training_data is None or len(training_data) < 100:
        print("\n❌ Not enough training data!")
        print("Minimum requirements:")
        print("  - At least 10 users with interactions")
        print("  - At least 5 interactions per user")
        print("\nRun: python data_generator.py")
        sys.exit(1)
    
    # Train DIN model
    din_model = train_din_model(training_data, epochs=15, batch_size=32)
    
    print("\n" + "="*60)
    print("✅ Training Pipeline Completed!")
    print("="*60)
    print(f"Model saved: ml_models/saved_models/din_model_best.pth")
    print("="*60)
