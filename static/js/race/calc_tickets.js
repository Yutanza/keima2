/**
 * 券種・方式・列ごとの選択番号配列から、重複のない買い目文字列配列を生成する
 */
export function calc_買い目組み合わせ(券種情報, 選択方式, 列別選択配列) {
    // 1. 単勝・複勝（1列のみ）
    if (!券種情報.方式選択対象) {
        return 列別選択配列[0].map(番号 => `${番号}`);
    }

    // 2. ボックス方式（1列で選択した全頭の組み合わせを展開）
    if (選択方式 === "box") {
        const 対象配列 = 列別選択配列[0];
        if (券種情報.選択数 === 2) {
            return 券種情報.着順指定
                ? calc_2頭順列(対象配列, 対象配列)
                : calc_2頭組合せ重複なし(対象配列, 対象配列);
        }
        if (券種情報.選択数 === 3) {
            return 券種情報.着順指定
                ? calc_3頭順列(対象配列, 対象配列, 対象配列)
                : calc_3頭組合せ重複なし(対象配列, 対象配列, 対象配列);
        }
    }

    // 3. ながし方式（第1列＝軸1頭、第2列＝相手複数頭）
    if (選択方式 === "nagashi") {
        const 軸配列 = 列別選択配列[0];
        const 相手配列 = 列別選択配列[1];
        if (軸配列.length !== 1 || 相手配列.length === 0) return [];

        const 軸番号 = 軸配列[0];
        const 有効相手配列 = 相手配列.filter(番号 => 番号 !== 軸番号);

        if (券種情報.選択数 === 2) {
            return 券種情報.着順指定
                ? 有効相手配列.map(相手 => `${軸番号} → ${相手}`)
                : 有効相手配列.map(相手 => {
                    const 昇順 = [軸番号, 相手].sort((a, b) => a - b);
                    return `${昇順[0]} - ${昇順[1]}`;
                });
        }

        if (券種情報.選択数 === 3) {
            if (有効相手配列.length < 2) return [];
            return 券種情報.着順指定
                ? calc_3頭順列([軸番号], 有効相手配列, 有効相手配列)
                : calc_3頭組合せ重複なし([軸番号], 有効相手配列, 有効相手配列);
        }
    }

    // 4. 通常／フォーメーション方式（頭数分の列を自由選択）
    if (選択方式 === "formation") {
        if (券種情報.選択数 === 2) {
            return 券種情報.着順指定
                ? calc_2頭順列(列別選択配列[0], 列別選択配列[1])
                : calc_2頭組合せ重複なし(列別選択配列[0], 列別選択配列[1]);
        }
        if (券種情報.選択数 === 3) {
            return 券種情報.着順指定
                ? calc_3頭順列(列別選択配列[0], 列別選択配列[1], 列別選択配列[2])
                : calc_3頭組合せ重複なし(列別選択配列[0], 列別選択配列[1], 列別選択配列[2]);
        }
    }

    return [];
}

function calc_2頭順列(一頭目配列, 二頭目配列) {
    const 結果配列 = [];
    for (const a of 一頭目配列) {
        for (const b of 二頭目配列) {
            if (a !== b) 結果配列.push(`${a} → ${b}`);
        }
    }
    return 結果配列;
}

function calc_2頭組合せ重複なし(一頭目配列, 二頭目配列) {
    const 重複排除集合 = new Set();
    for (const a of 一頭目配列) {
        for (const b of 二頭目配列) {
            if (a === b) continue;
            const 昇順ペア = [a, b].sort((x, y) => x - y);
            重複排除集合.add(`${昇順ペア[0]} - ${昇順ペア[1]}`);
        }
    }
    return Array.from(重複排除集合);
}

function calc_3頭順列(一頭目配列, 二頭目配列, 三頭目配列) {
    const 結果配列 = [];
    for (const a of 一頭目配列) {
        for (const b of 二頭目配列) {
            if (a === b) continue;
            for (const c of 三頭目配列) {
                if (a === c || b === c) continue;
                結果配列.push(`${a} → ${b} → ${c}`);
            }
        }
    }
    return 結果配列;
}

function calc_3頭組合せ重複なし(一頭目配列, 二頭目配列, 三頭目配列) {
    const 重複排除集合 = new Set();
    for (const a of 一頭目配列) {
        for (const b of 二頭目配列) {
            if (a === b) continue;
            for (const c of 三頭目配列) {
                if (a === c || b === c) continue;
                const 昇順組 = [a, b, c].sort((x, y) => x - y);
                重複排除集合.add(`${昇順組[0]} - ${昇順組[1]} - ${昇順組[2]}`);
            }
        }
    }
    return Array.from(重複排除集合);
}
