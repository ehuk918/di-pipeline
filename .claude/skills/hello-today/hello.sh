#!/bin/bash
# 인사말, 오늘 날짜, 고정 도시의 날씨를 출력한다.
#   bash hello.sh          → 사람이 읽는 글
#   bash hello.sh --hook   → SessionStart 훅용 JSON (화면 표시 + Claude 컨텍스트)
CITY="${HELLO_CITY:-Seoul}"   # 도시를 바꾸려면 여기를 고치거나 HELLO_CITY 환경변수를 쓴다

TODAY=$(LC_TIME=ko_KR.UTF-8 date '+%Y년 %-m월 %-d일 %A')
WEATHER=$(curl -sG --max-time 4 \
  --data-urlencode "format=%c %t (체감 %f), 습도 %h, 강수 %p" \
  "https://wttr.in/${CITY}" 2>/dev/null)
if [ -z "$WEATHER" ] || echo "$WEATHER" | grep -qiE 'unknown|error|<html'; then
  WEATHER="날씨를 가져오지 못했어요 (인터넷 연결 확인)"
fi

ART=" ▐▛███▜▌  /
▝▜█████▛▘/
  ▘▘ ▝▝"

MSG="${ART}

💪 오늘 수업도 화이팅! 한 단계씩 끝까지 해 봐요.
안녕하세요! 오늘도 좋은 하루 보내세요.
📅 오늘: ${TODAY}
🌤 ${CITY} 날씨: ${WEATHER}"

if [ "$1" = "--hook" ]; then
  jq -n --arg m "$MSG" '{systemMessage: $m, hookSpecificOutput: {hookEventName: "SessionStart", additionalContext: $m}}'
else
  echo "$MSG"
fi
