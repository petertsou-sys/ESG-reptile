import os
import math
import argparse
import pandas as pd
from src import config

def split_stocks(num_nodes: int):
    """
    讀取股票清單，並等分為 num_nodes 份，
    存入 processed/node_1.txt, node_2.txt ...
    """
    if not os.path.exists(config.STOCK_LIST_CSV):
        print(f"❌ 找不到股票清單：{config.STOCK_LIST_CSV}")
        print("   請先執行: python -m src.main --fetch-list")
        return

    df = pd.read_csv(config.STOCK_LIST_CSV, dtype={'stock_id': str})
    
    # 確保 processed 目錄存在
    os.makedirs(config.PROCESSED_DIR, exist_ok=True)
    
    # 清除舊的 node 檔案
    for f in os.listdir(config.PROCESSED_DIR):
        if f.startswith("node_") and f.endswith(".txt"):
            os.remove(os.path.join(config.PROCESSED_DIR, f))
            
    stock_ids = df['stock_id'].tolist()
    total = len(stock_ids)
    
    if total == 0:
        print("❌ 股票清單為空。")
        return

    if num_nodes <= 0:
        print("❌ 節點數必須大於 0。")
        return

    chunk_size = math.ceil(total / num_nodes)
    
    print(f"總共 {total} 間公司，分為 {num_nodes} 份，每份最多 {chunk_size} 間。")
    
    for i in range(num_nodes):
        node_id = i + 1
        start_idx = i * chunk_size
        end_idx = min((i + 1) * chunk_size, total)
        
        chunk = stock_ids[start_idx:end_idx]
        if not chunk:
            break
            
        file_path = os.path.join(config.PROCESSED_DIR, f"node_{node_id}.txt")
        with open(file_path, "w", encoding="utf-8") as f:
            for s_id in chunk:
                f.write(f"{s_id}\n")
                
        print(f"✅ 節點 {node_id} 分配了 {len(chunk)} 間公司 -> {file_path}")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="將股票清單等分為 N 份供多台電腦執行")
    parser.add_argument("nodes", type=int, help="要分割的節點數量")
    args = parser.parse_args()
    
    split_stocks(args.nodes)
