export class 購入予定管理器 {
    constructor(一覧領域要素, 合計表示要素, 送信欄要素, 確定ボタン要素) {
        this.購入予定配列 = [];
        this.一覧領域 = 一覧領域要素;
        this.合計表示 = 合計表示要素;
        this.送信欄 = 送信欄要素;
        this.確定ボタン = 確定ボタン要素;

        this.一覧領域.addEventListener("click", (e) => {
            if (!e.target.classList.contains("削除ボタン")) return;
            const 削除索引 = parseInt(e.target.dataset.idx, 10);
            this.削除実行(削除索引);
        });
    }

    追加実行(明細データ) {
        this.購入予定配列.push(明細データ);
        this.描画更新();
    }

    削除実行(削除索引) {
        this.購入予定配列.splice(削除索引, 1);
        this.描画更新();
    }

    描画更新() {
        if (this.購入予定配列.length === 0) {
            this.一覧領域.innerHTML = '<div class="未選択案内">まだ買い目が追加されていません</div>';
            this.合計表示.textContent = "0";
            this.送信欄.value = "[]";
            this.確定ボタン.disabled = true;
            return;
        }

        this.一覧領域.innerHTML = "";
        let 合計金額 = 0;

        this.購入予定配列.forEach((明細, 索引) => {
            合計金額 += 明細.小計;
            const 明細要素 = document.createElement("div");
            明細要素.className = "購入明細行";
            明細要素.innerHTML = `
                <div>
                    <strong>[${明細.券種名} / ${明細.方式名}]</strong> ${明細.買い目表示}<br>
                    <span class="購入明細内訳">${明細.点数}点 × ${明細.単価.toLocaleString()}円 ＝ ${明細.小計.toLocaleString()}円</span>
                </div>
                <button type="button" class="削除ボタン" data-idx="${索引}">削除</button>
            `;
            this.一覧領域.appendChild(明細要素);
        });

        this.合計表示.textContent = 合計金額.toLocaleString();
        this.送信欄.value = JSON.stringify(this.購入予定配列);
        this.確定ボタン.disabled = false;
    }
}
