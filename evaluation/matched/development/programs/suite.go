package main

import (
	"fmt"
	"io"
	"os"
)

func smooth(x, y int64) int64 {
	return (3*x + y) / 4
}

func process(data []byte) int64 {
	if len(data) == 0 || len(data) > 4194304 {
		return -1
	}
	mode := data[0]
	if mode != 's' && mode != 'a' && mode != 'e' && mode != 'd' {
		return -1
	}
	var total, prior, digits int64
	var counts [256]int64
	for _, b := range data[1:] {
		x := int64(b)
		switch {
		case mode == 's':
			if x >= 65 && x <= 90 {
				x += 32
			}
			prior = prior%16777216*256 + x
			if prior == 1953655151 {
				total++
			}
		case mode == 'a':
			prior = smooth(x, prior)
			total += prior
		case mode == 'e':
			total += counts[x]
			counts[x]++
		case x == 10 && digits > 0:
			total += prior
			prior, digits = 0, 0
		case x >= 48 && x <= 57 && digits < 5:
			prior = prior*10 + x - 48
			digits++
		default:
			return -1
		}
	}
	if digits != 0 {
		return -1
	}
	return total
}

func main() {
	data, err := io.ReadAll(io.LimitReader(os.Stdin, 4194305))
	answer := process(data)
	if answer < 0 || err != nil {
		os.Exit(1)
	}
	fmt.Println(answer)
}
