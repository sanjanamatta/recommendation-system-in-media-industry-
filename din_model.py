import torch
import torch.nn as nn
import torch.nn.functional as F
import numpy as np

class AttentionLayer(nn.Module):
    """Attention mechanism for DIN"""
    
    def __init__(self, embedding_dim):
        super(AttentionLayer, self).__init__()
        self.attention_net = nn.Sequential(
            nn.Linear(embedding_dim * 4, 80),
            nn.ReLU(),
            nn.Linear(80, 40),
            nn.ReLU(),
            nn.Linear(40, 1)
        )
    
    def forward(self, query, keys, keys_length):
        """
        query: candidate item embedding [batch_size, embedding_dim]
        keys: user behavior sequence [batch_size, seq_length, embedding_dim]
        keys_length: actual length of each sequence [batch_size]
        """
        batch_size, seq_length, embedding_dim = keys.size()
        
        # Expand query to match sequence length
        query_expanded = query.unsqueeze(1).expand(-1, seq_length, -1)
        
        # Concatenate features for attention
        attention_input = torch.cat([
            query_expanded,
            keys,
            query_expanded - keys,
            query_expanded * keys
        ], dim=-1)
        
        # Calculate attention scores
        attention_scores = self.attention_net(attention_input).squeeze(-1)
        
        # Mask padding positions
        mask = torch.arange(seq_length).expand(batch_size, seq_length).to(keys.device)
        mask = mask < keys_length.unsqueeze(1)
        attention_scores = attention_scores.masked_fill(~mask, float('-inf'))
        
        # Apply softmax
        attention_weights = F.softmax(attention_scores, dim=1)
        
        # Weighted sum
        output = torch.sum(keys * attention_weights.unsqueeze(-1), dim=1)
        
        return output, attention_weights


class DINModel(nn.Module):
    """Deep Interest Network for Recommendation"""
    
    def __init__(self, n_items, n_categories, embedding_dim=32, hidden_dims=[128, 64]):
        super(DINModel, self).__init__()
        
        self.embedding_dim = embedding_dim
        
        # Embeddings
        self.item_embedding = nn.Embedding(n_items + 1, embedding_dim, padding_idx=0)
        self.category_embedding = nn.Embedding(n_categories + 1, embedding_dim, padding_idx=0)
        
        # Attention layer
        self.attention = AttentionLayer(embedding_dim * 2)
        
        # MLP layers
        mlp_input_dim = embedding_dim * 4 + 10  # candidate + user_history + user_features
        
        layers = []
        input_dim = mlp_input_dim
        for hidden_dim in hidden_dims:
            layers.append(nn.Linear(input_dim, hidden_dim))
            layers.append(nn.BatchNorm1d(hidden_dim))
            layers.append(nn.ReLU())
            layers.append(nn.Dropout(0.3))
            input_dim = hidden_dim
        
        layers.append(nn.Linear(input_dim, 1))
        layers.append(nn.Sigmoid())
        
        self.mlp = nn.Sequential(*layers)
    
    def forward(self, candidate_items, candidate_categories, 
                history_items, history_categories, history_length, user_features):
        """
        Forward pass
        candidate_items: [batch_size]
        candidate_categories: [batch_size]
        history_items: [batch_size, seq_length]
        history_categories: [batch_size, seq_length]
        history_length: [batch_size]
        user_features: [batch_size, feature_dim]
        """
        # Candidate embeddings
        candidate_item_emb = self.item_embedding(candidate_items)
        candidate_cat_emb = self.category_embedding(candidate_categories)
        candidate_emb = torch.cat([candidate_item_emb, candidate_cat_emb], dim=-1)
        
        # History embeddings
        history_item_emb = self.item_embedding(history_items)
        history_cat_emb = self.category_embedding(history_categories)
        history_emb = torch.cat([history_item_emb, history_cat_emb], dim=-1)
        
        # Attention mechanism
        user_interest, _ = self.attention(candidate_emb, history_emb, history_length)
        
        # Concatenate all features
        mlp_input = torch.cat([
            candidate_emb,
            user_interest,
            user_features
        ], dim=-1)
        
        # MLP prediction
        output = self.mlp(mlp_input)
        
        return output


class DINRecommender:
    """Wrapper class for DIN model inference"""
    
    def __init__(self, model_path=None):
        self.device = torch.device('cuda' if torch.cuda.is_available() else 'cpu')
        self.model = None
        self.item_mapping = {}
        self.category_mapping = {}
        
        if model_path:
            self.load_model(model_path)
    
    def load_model(self, model_path):
        """Load trained model"""
        checkpoint = torch.load(model_path, map_location=self.device)
        
        self.model = DINModel(
            n_items=checkpoint['n_items'],
            n_categories=checkpoint['n_categories'],
            embedding_dim=checkpoint.get('embedding_dim', 32)
        )
        
        self.model.load_state_dict(checkpoint['model_state_dict'])
        self.model.to(self.device)
        self.model.eval()
        
        self.item_mapping = checkpoint['item_mapping']
        self.category_mapping = checkpoint['category_mapping']
    
    def predict(self, candidate_items, candidate_categories, 
                history_items, history_categories, user_features):
        """Make predictions"""
        
        with torch.no_grad():
            # Convert to tensors
            candidate_items_t = torch.LongTensor(candidate_items).to(self.device)
            candidate_categories_t = torch.LongTensor(candidate_categories).to(self.device)
            history_items_t = torch.LongTensor(history_items).to(self.device)
            history_categories_t = torch.LongTensor(history_categories).to(self.device)
            history_length_t = torch.LongTensor([len(h) for h in history_items]).to(self.device)
            user_features_t = torch.FloatTensor(user_features).to(self.device)
            
            # Predict
            scores = self.model(
                candidate_items_t,
                candidate_categories_t,
                history_items_t,
                history_categories_t,
                history_length_t,
                user_features_t
            )
            
            return scores.cpu().numpy()
